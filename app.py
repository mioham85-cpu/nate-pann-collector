# -*- coding: utf-8 -*-
"""
네이트판 이슈 수집기 - Streamlit 웹앱
모바일에서도 사용 가능한 간단한 인터페이스
"""

import streamlit as st
import requests
from bs4 import BeautifulSoup
import gspread
from google.oauth2.service_account import Credentials
from openai import OpenAI
import time
import json
import os
from datetime import datetime

# 페이지 설정 (모바일 친화적)
st.set_page_config(
    page_title="네이트판 이슈 수집기",
    page_icon="📰",
    layout="centered"
)

# 모바일 친화적 CSS 스타일
st.markdown("""
<style>
    .stButton > button {
        width: 100%;
        height: 80px;
        font-size: 24px;
        font-weight: bold;
        background-color: #FF6B6B;
        color: white;
        border-radius: 15px;
        border: none;
        margin-top: 20px;
    }
    .stButton > button:hover {
        background-color: #FF5252;
    }
    .status-box {
        padding: 15px;
        border-radius: 10px;
        margin: 10px 0;
        font-size: 16px;
    }
    .success { background-color: #D4EDDA; color: #155724; }
    .progress { background-color: #FFF3CD; color: #856404; }
    .info { background-color: #D1ECF1; color: #0C5460; }
</style>
""", unsafe_allow_html=True)


def get_unsplash_image(keyword="lifestyle"):
    """Unsplash에서 무료 이미지 URL 가져오기"""
    keywords = ["lifestyle", "people", "community", "social", "conversation", "happy"]
    import random
    selected = random.choice(keywords)
    return f"https://source.unsplash.com/800x600/?{selected}"


def scrape_nate_pann(status_placeholder):
    """네이트판 베스트 글 5개 수집 (Headless 방식 - requests 사용)"""
    
    status_placeholder.markdown("🔍 **네이트판 접속 중...**")
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://pann.nate.com/"
    }
    
    base_url = "https://pann.nate.com"
    ranking_url = f"{base_url}/talk/ranking/d"
    
    try:
        response = requests.get(ranking_url, headers=headers, timeout=10)
        response.encoding = 'utf-8'
        soup = BeautifulSoup(response.text, 'html.parser')
        
        articles = []
        
        # 랭킹 목록에서 상위 5개 글 추출
        ranking_items = soup.select('ul > li')[:10]  # 여유있게 가져옴
        
        collected = 0
        for item in ranking_items:
            if collected >= 5:
                break
                
            # 제목과 링크 찾기
            title_elem = item.select_one('h2') or item.select_one('a')
            if not title_elem:
                continue
                
            title = title_elem.get_text(strip=True)
            if not title or len(title) < 3:
                continue
            
            # 링크 추출
            link_elem = item.select_one('a[href*="/talk/"]')
            if link_elem:
                link = link_elem.get('href', '')
                if not link.startswith('http'):
                    link = base_url + link
            else:
                link = ""
            
            # 조회수, 추천수 추출
            views = "0"
            likes = "0"
            stat_texts = item.get_text()
            if "조회" in stat_texts:
                import re
                view_match = re.search(r'조회\s*([\d,]+)', stat_texts)
                if view_match:
                    views = view_match.group(1)
                like_match = re.search(r'추천\s*([\d,]+)', stat_texts)
                if like_match:
                    likes = like_match.group(1)
            
            status_placeholder.markdown(f"📄 **수집 중: {title[:30]}...**")
            
            # 본문 내용 가져오기
            content = ""
            image_url = ""
            
            if link:
                try:
                    time.sleep(0.5)  # 서버 부하 방지
                    detail_response = requests.get(link, headers=headers, timeout=10)
                    detail_response.encoding = 'utf-8'
                    detail_soup = BeautifulSoup(detail_response.text, 'html.parser')
                    
                    # 본문 내용 추출
                    content_area = detail_soup.select_one('.posting-content') or \
                                   detail_soup.select_one('.content') or \
                                   detail_soup.select_one('#contentArea')
                    
                    if content_area:
                        content = content_area.get_text(strip=True)[:500]
                    
                    # 이미지 URL 추출
                    img_elem = detail_soup.select_one('.posting-content img') or \
                               detail_soup.select_one('.content img')
                    if img_elem:
                        image_url = img_elem.get('src', '')
                        if image_url and not image_url.startswith('http'):
                            image_url = "https:" + image_url if image_url.startswith('//') else base_url + image_url
                    
                except Exception as e:
                    content = "본문 수집 실패"
            
            # 이미지가 없으면 Unsplash 이미지 사용
            if not image_url:
                image_url = get_unsplash_image()
            
            articles.append({
                "rank": collected + 1,
                "title": title,
                "content": content if content else "내용 없음",
                "views": views,
                "likes": likes,
                "link": link,
                "image_url": image_url
            })
            
            collected += 1
        
        return articles
        
    except Exception as e:
        st.error(f"수집 중 오류 발생: {str(e)}")
        return []


def rewrite_with_gpt(article, status_placeholder, openai_api_key):
    """GPT-4o로 친근한 커뮤니티 말투로 재작성"""
    
    status_placeholder.markdown(f"✍️ **AI 글쓰기 중: {article['title'][:20]}...**")
    
    client = OpenAI(api_key=openai_api_key)
    
    prompt = f"""
다음 네이트판 게시글을 친근한 커뮤니티 말투로 재작성해주세요.

원본 제목: {article['title']}
원본 내용: {article['content'][:300]}

요구사항:
1. ~요, ~임, ~ㅋㅋ 같은 친근한 말투 사용
2. 이모티콘 적절히 활용
3. 마지막에 댓글 유도 문구 추가 (예: "너희들 생각은 어때?", "댓글로 알려줘!")
4. 전체 길이는 200자 내외로

재작성된 제목:
재작성된 본문:
"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": "당신은 한국 온라인 커뮤니티에서 활동하는 친근한 글쓴이입니다."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=500,
            temperature=0.8
        )
        
        result = response.choices[0].message.content
        
        # 제목과 본문 분리
        lines = result.strip().split('\n')
        new_title = article['title']
        new_content = result
        
        for i, line in enumerate(lines):
            if '재작성된 제목:' in line:
                new_title = line.replace('재작성된 제목:', '').strip()
                if not new_title and i + 1 < len(lines):
                    new_title = lines[i + 1].strip()
            elif '재작성된 본문:' in line:
                new_content = '\n'.join(lines[i+1:]).strip()
                break
        
        return {
            "new_title": new_title if new_title else article['title'],
            "new_content": new_content
        }
        
    except Exception as e:
        return {
            "new_title": article['title'],
            "new_content": f"AI 재작성 실패: {str(e)}"
        }


def save_to_google_sheet(data, status_placeholder, credentials_json, sheet_url):
    """구글 스프레드시트에 저장"""
    
    status_placeholder.markdown("💾 **구글 시트에 저장 중...**")
    
    try:
        # 인증 설정
        scopes = [
            'https://www.googleapis.com/auth/spreadsheets',
            'https://www.googleapis.com/auth/drive'
        ]
        
        # JSON 문자열을 딕셔너리로 변환
        if isinstance(credentials_json, str):
            creds_dict = json.loads(credentials_json)
        else:
            creds_dict = credentials_json
            
        credentials = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        gc = gspread.authorize(credentials)
        
        # 스프레드시트 열기 (URL에서 ID 추출)
        sheet_id = sheet_url.split('/d/')[1].split('/')[0] if '/d/' in sheet_url else sheet_url
        spreadsheet = gc.open_by_key(sheet_id)
        worksheet = spreadsheet.sheet1
        
        # 헤더 확인 및 추가
        try:
            existing_headers = worksheet.row_values(1)
        except:
            existing_headers = []
        
        headers = ["수집일시", "순위", "원본제목", "재작성제목", "재작성본문", "조회수", "추천수", "이미지URL", "원본링크"]
        
        if not existing_headers:
            worksheet.append_row(headers)
        
        # 데이터 추가
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        
        for item in data:
            row = [
                now,
                item['rank'],
                item['title'],
                item['new_title'],
                item['new_content'],
                item['views'],
                item['likes'],
                item['image_url'],
                item['link']
            ]
            worksheet.append_row(row)
            time.sleep(0.3)  # API 제한 방지
        
        return True
        
    except Exception as e:
        st.error(f"구글 시트 저장 실패: {str(e)}")
        return False


def main():
    st.title("📰 네이트판 이슈 수집기")
    st.markdown("**모바일에서도 간편하게!**")
    
    st.markdown("---")
    
    # 사이드바: API 설정
    with st.sidebar:
        st.header("⚙️ 설정")
        
        openai_api_key = st.text_input(
            "OpenAI API 키",
            type="password",
            help="GPT-4o 사용을 위한 API 키"
        )
        
        sheet_url = st.text_input(
            "구글 시트 URL",
            help="결과를 저장할 구글 스프레드시트 주소"
        )
        
        credentials_json = st.text_area(
            "구글 서비스 계정 JSON",
            height=100,
            help="구글 클라우드에서 발급받은 서비스 계정 키 (JSON 전체 붙여넣기)"
        )
        
        st.markdown("---")
        st.markdown("### 📖 사용 방법")
        st.markdown("""
        1. OpenAI API 키 입력
        2. 구글 시트 URL 입력
        3. 서비스 계정 JSON 붙여넣기
        4. **수집 시작** 버튼 클릭!
        """)
    
    # 메인 영역: 시작 버튼
    if st.button("🚀 네이트판 이슈 수집 시작", key="start_btn"):
        
        # 설정 확인
        if not openai_api_key:
            st.error("⚠️ OpenAI API 키를 입력해주세요!")
            return
        if not sheet_url:
            st.error("⚠️ 구글 시트 URL을 입력해주세요!")
            return
        if not credentials_json:
            st.error("⚠️ 구글 서비스 계정 JSON을 입력해주세요!")
            return
        
        # 진행 상황 표시 영역
        status_placeholder = st.empty()
        progress_bar = st.progress(0)
        
        # 1단계: 네이트판 수집
        status_placeholder.markdown("### 🔍 1단계: 네이트판 수집 중...")
        articles = scrape_nate_pann(status_placeholder)
        progress_bar.progress(30)
        
        if not articles:
            st.error("❌ 글 수집에 실패했습니다. 나중에 다시 시도해주세요.")
            return
        
        st.success(f"✅ {len(articles)}개 글 수집 완료!")
        
        # 2단계: AI 재작성
        status_placeholder.markdown("### ✍️ 2단계: AI 글쓰기 중...")
        
        for i, article in enumerate(articles):
            rewritten = rewrite_with_gpt(article, status_placeholder, openai_api_key)
            articles[i]['new_title'] = rewritten['new_title']
            articles[i]['new_content'] = rewritten['new_content']
            progress_bar.progress(30 + int((i + 1) / len(articles) * 40))
        
        st.success("✅ AI 재작성 완료!")
        
        # 3단계: 구글 시트 저장
        status_placeholder.markdown("### 💾 3단계: 구글 시트 저장 중...")
        
        success = save_to_google_sheet(articles, status_placeholder, credentials_json, sheet_url)
        progress_bar.progress(100)
        
        if success:
            status_placeholder.empty()
            st.balloons()
            st.success("🎉 모든 작업이 완료되었습니다!")
            st.markdown(f"👉 [구글 시트에서 확인하기]({sheet_url})")
            
            # 결과 미리보기
            st.markdown("---")
            st.markdown("### 📋 수집 결과 미리보기")
            
            for article in articles:
                with st.expander(f"#{article['rank']} {article['new_title'][:30]}..."):
                    st.markdown(f"**재작성 본문:**")
                    st.write(article['new_content'])
                    st.markdown(f"👁️ 조회: {article['views']} | 👍 추천: {article['likes']}")
                    st.image(article['image_url'], width=200)
        else:
            st.error("❌ 구글 시트 저장에 실패했습니다.")


if __name__ == "__main__":
    main()
