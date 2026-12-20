#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""게임별·서버별 시세 페이지(10개) 빌드 스크립트 — 이득 연구소

원본은 game-deal/prices.json 하나입니다. 이 스크립트는 그 파일을 읽어
game-info/price-{game.id}.html 10개를 정적 HTML로 다시 만듭니다.
(정적 표 + JSON-LD는 JS 없이도 읽히고, 같은 표를 페이지 로드 시 fetch로 최신화합니다.)

함께 갱신하는 것
  - sitemap.xml   : 10개 시세 페이지 + prices.html + game-info/ 의 lastmod
  - llms.txt      : "게임별 서버별 시세 페이지" 블록
  - game-info/index.html : <!-- price-pages:start --> ~ <!-- price-pages:end --> 카드 블록
  - game-info/prices.html, game-info/index.html : JSON-LD dateModified

사용법
    python3 scripts/build_game_price_pages.py                # prices.json 기준
    python3 scripts/build_game_price_pages.py --date 2026-12-15
    python3 scripts/build_game_price_pages.py --dry-run      # 파일 쓰지 않고 결과만
"""

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

SITE = "https://dlqudrjs123456-hub.github.io"
BRAND = "이득 연구소"
TODAY = dt.date.today()

ROOT = Path(__file__).resolve().parents[1]          # apps/root-site
PRICES_JSON = ROOT / "game-deal" / "prices.json"
OUT_DIR = ROOT / "game-info"
SITEMAP = ROOT / "sitemap.xml"
LLMS = ROOT / "llms.txt"
HUB = OUT_DIR / "index.html"
PRICES_HTML = OUT_DIR / "prices.html"

INDEXNOW_KEY = "a34bf56a3f554a4ca7337946e490cf91"

# ── 게임별 문구(SEO·GEO용) ────────────────────────────────────────────────
# 토큰: {name} {money} {cheapSrv} {cheapPrice} {priceySrv} {priceyPrice}
#       {unit} {nSrv} {quoteDate} {minOrder} {minOrderSrv} {updatedLabel}
GAME_COPY = {
    "maple-story": {
        "title_srv": ["스카니아", "루나", "엘리시움"],
        "h1": "메이플스토리 메소 시세, 서버별로 얼마일까",
        "intro": (
            "메이플스토리는 서버마다 메소 수요가 달라서, 같은 게임인데도 1억 메소 가격이 거의 두 배 가까이 벌어지기도 합니다. "
            "표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, 가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. "
            "스카니아·루나·엘리시움처럼 유저가 몰리는 본섭 서버는 메소가 비싸고, 에오스처럼 물량이 많은 서버는 쌉니다."
        ),
        "insight": (
            "메이플스토리에서 메소를 살 때 가장 많이 하는 실수는 서버를 확인하지 않고 단가만 보는 것입니다. "
            "같은 1억 메소라도 {cheapSrv}와 {priceySrv}의 차이는 {gap}원이고, 10억을 산다면 그 차이가 열 배로 커집니다. "
            "본인 캐릭터가 있는 서버가 아니라면 서버 이동 비용까지 계산해야 실제 이득이 남습니다."
        ),
        "read": (
            "아이디팜 값은 ‘최저가 물품’ 하나의 1억 메소당 단가라서 최소 구매 금액이 함께 붙습니다. "
            "스카니아·루나·엘리시움은 최소 1만 원대부터 살 수 있고, 에오스·서버전체는 최소 60만~86만 원대라 대량 구매용입니다. "
            "아이템매니아는 전일({quoteDate}) 일자별 최저가를 1억 메소당으로 맞춰 비교했습니다."
        ),
        "faq_extra": (
            "1억 메소와 10억 메소 중 어느 쪽이 유리한가요?",
            "표시 단가는 모두 1억 메소당이라 10억을 사면 그 열 배입니다. 다만 아이디팜 최소 구매 금액이 서버마다 달라서, "
            "소액만 필요하면 최소 구매가 낮은 서버 매물을, 대량이 필요하면 단가가 낮은 서버 매물을 고르는 편이 낫습니다. "
            "실제 결제 금액은 각 사이트 링크에서 수량을 넣어 확인하세요."
        ),
    },
    "maple-world": {
        "title_srv": ["메이플플래닛", "아르테일", "로나"],
        "title": "메이플월드 메소 시세 — 메이플플래닛·아르테일·로나 월드별 단가 아이디팜·아이템매니아 비교 | 이득 연구소",
        "name_label": "메이플월드(메이플스토리월드)",
        "h1": "메이플월드(메이플스토리월드) 메소 시세, 월드별로",
        "intro": (
            "메이플월드(메이플스토리월드)는 ‘월드’마다 경제가 완전히 따로 돌아가서 메소 가격 차이가 게임 안에서 가장 크게 나는 편입니다. "
            "표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, 가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. "
            "메이플플래닛은 100만 메소 기준, 나머지 월드는 1억 메소 기준으로 적었으니 단가 기준을 먼저 확인하세요."
        ),
        "insight": (
            "메이플스토리월드는 아이템매니아가 이 게임의 최저가를 공개하지 않아, 표에서 아이템매니아 값은 전일 평균 시세입니다. "
            "그래서 ‘동일’·‘최저’ 배지는 붙지 않고 ‘평균가 대비’로만 비교합니다. "
            "아이디팜에 매물이 없는 아르테일·로나·메이플스타는 아이템매니아 시세만 실었습니다."
        ),
        "read": (
            "메이플플래닛 행만 100만 메소당이고 다른 행은 1억 메소당입니다. 두 값을 그대로 비교하면 100배 차이가 나므로, "
            "1억 메소로 환산해 보려면 메이플플래닛 단가에 100을 곱해 보세요(표시값 × 100). "
            "아이템매니아 값은 전일({quoteDate}) 평균입니다."
        ),
        "faq_extra": (
            "메이플스토리월드는 왜 아이템매니아 최저가가 없나요?",
            "아이템매니아가 메이플스토리월드 게임머니 시세에서 최저가를 함께 공개하지 않기 때문입니다. "
            "이 경우 평균 시세만 표에 넣고 ‘평균’ 배지를 붙여, 최저가끼리 비교하는 다른 게임과 섞이지 않게 했습니다."
        ),
    },
    "mapleland": {
        "title_srv": ["서버전체", "일반"],
        "title": "메이플랜드 메소 시세 — 100만 메소 가격·서버전체 vs 일반 아이디팜·아이템매니아 비교 | 이득 연구소",
        "h1": "메이플랜드 메소 시세, 100만 메소 기준으로",
        "intro": (
            "메이플랜드는 100만 메소당 단가로 거래되고, 서버를 지정하지 않고 받는 ‘서버전체’ 매물이 일반 지정 서버보다 쌉니다. "
            "표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, 가장 높은 쪽은 {priceySrv} {priceyPrice}원입니다(100만 메소당). "
            "아이템매니아 게임머니 시세에는 메이플랜드가 없어서 아이디팜 값만 비교합니다."
        ),
        "insight": (
            "메이플랜드는 아이템매니아에 게임머니 시세가 없어 두 사이트 비교가 되지 않는 유일한 게임입니다. "
            "대신 아이디팜 안에서 ‘서버전체’와 ‘지정 서버’의 차이를 보면 됩니다. 서버전체는 어느 서버로 받을지 판매자가 정하는 대신 단가가 낮고, "
            "지정 서버는 원하는 서버로 정확히 받는 대신 단가가 조금 높습니다."
        ),
        "read": (
            "100만 메소당 단가이므로 1억 메소를 사려면 100을 곱하면 됩니다. 최소 구매 금액이 서버전체 19만 원대, "
            "일반 지정 서버 36만 원대로 다르니, 소액 구매라면 최소 구매가 낮은 쪽을 고르세요. "
            "프리미엄 매물은 같은 100만 메소라도 단가가 더 높습니다."
        ),
        "faq_extra": (
            "메이플랜드 메소는 아이템매니아에서 못 사나요?",
            "아이템매니아 게임머니 시세 목록에 메이플랜드가 없습니다. 그래서 이 페이지의 메이플랜드 시세는 아이디팜 매물 기준이며, "
            "다른 사이트를 함께 보려면 아이템매니아가 아닌 개별 거래소에서 직접 확인해야 합니다."
        ),
    },
    "lineage-classic": {
        "title_srv": ["데포로쥬", "켄라우헬", "아덴"],
        "h1": "리니지 클래식 아데나 시세, 서버별로",
        "intro": (
            "리니지 클래식은 1,000 아데나당 단가로 거래되고, 서버별 편차가 큰 편입니다. "
            "표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, 가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. "
            "데포로쥬·켄라우헬은 1,000 아데나 매물, 아덴은 10만 아데나 매물을 1,000 아데나당으로 환산해 비교했습니다."
        ),
        "insight": (
            "리니지 클래식은 서버마다 최저가 상위 매물의 수량이 달라서 단가만 보고 고르면 최소 구매에서 막히기 쉽습니다. "
            "데포로쥬는 최소 구매가 20만 원대라 소액 구매에 불리하고, 크리스터·파아그리오처럼 최소 6만~8만 원대인 서버가 접근하기 쉽습니다. "
            "아이템매니아는 이 게임의 최저가 대신 전일 평균 시세를 공개해, 표에서 ‘평균가 대비’로 비교합니다."
        ),
        "read": (
            "아이디팜은 1,000 아데나당 최저가 물품 단가, 아이템매니아는 1만 아데나당 평균을 1,000 아데나당으로 환산한 값입니다. "
            "평균과 최저가는 기준이 다르므로 배지를 ‘평균가 대비’로 표시했고, 같은 기준일 때만 우열을 단정할 수 있습니다. "
            "아이템매니아 값은 전일({quoteDate}) 시세입니다."
        ),
        "faq_extra": (
            "리니지 클래식 아데나를 팔 때 수수료는 얼마인가요?",
            "아이디팜 판매 수수료는 거래금액의 5%이고 최대 45,000원입니다. 100만 원어치를 팔면 수수료 45,000원을 빼고 "
            "954,000원을 받습니다. 아이템매니아·아이템베이·바로템과 비교한 표는 4사 수수료 비교 페이지에 있습니다."
        ),
    },
    "lineage-m": {
        "title_srv": ["데포로쥬", "켄라우헬", "오렌4"],
        "h1": "리니지M 다이아 시세, 서버별로",
        "intro": (
            "리니지M은 1,000 다이아당 단가로 거래됩니다. 표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, "
            "가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. 데포로쥬·켄라우헬은 아이템매니아에만 시세가 있고, "
            "오렌4·그림리퍼2·윈다우드2는 아이디팜 매물만 잡혔습니다."
        ),
        "insight": (
            "리니지M은 아이디팜 ‘최저가 물품’에 시세와 크게 벌어진 매물이 섞여 있어 단가만 보면 판단을 그르치기 쉽습니다. "
            "실제 대부분 매물은 1,000 다이아당 1만 8,000~2만 4,000원대이고, 표의 아이디팜 값은 가장 싼 매물 하나의 단가입니다. "
            "최소 구매 금액과 매물 수량을 링크에서 함께 확인하세요."
        ),
        "read": (
            "아이디팜은 최저가 1건의 1,000 다이아당 단가, 아이템매니아는 100 다이아·1만 다이아 기준 평균을 1,000 다이아당으로 환산한 값입니다. "
            "기준이 다르므로 ‘평균가 대비’로 표시했습니다. 아이템매니아 값은 전일({quoteDate}) 시세입니다."
        ),
        "faq_extra": (
            "리니지M 다이아 시세가 서버마다 왜 이렇게 다른가요?",
            "서버별 인구와 다이아 수요, 그리고 아이디팜에 올라온 최저가 매물의 수량·판매자 등급이 다르기 때문입니다. "
            "최저가 매물 하나가 표를 크게 흔들 수 있어, 이 페이지는 값과 함께 최소 구매 금액·매물 링크를 같이 보여 줍니다."
        ),
    },
    "lineage-w": {
        "title_srv": ["데스나이트01", "데몬03", "알폰스1"],
        "h1": "리니지W 다이아 시세, 서버별로",
        "intro": (
            "리니지W는 1,000 다이아당 단가로 거래되고, 매물 수가 적어 서버별 표본이 좁습니다. "
            "표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, 가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. "
            "아이디팜의 알폰스1은 아이템매니아에 없는 서버라 아이디팜 값만 실었습니다."
        ),
        "insight": (
            "리니지W는 거래 건수 자체가 적어서, 한 건이 팔리면 다음 최저가가 크게 뛰는 게임입니다. "
            "최소 구매 금액도 20만 원대부터 시작해 소액 구매에는 불리합니다. 표의 값은 확인 시점의 매물 1건 기준이므로, "
            "링크에서 지금 남아 있는 수량과 단가를 다시 확인하는 편이 안전합니다."
        ),
        "read": (
            "모든 행이 1,000 다이아당 단가입니다. 아이템매니아는 100 다이아 기준 평균을 1,000 다이아당으로 환산했고, "
            "최저가를 공개하지 않아 ‘평균가 대비’로 비교합니다. 아이템매니아 값은 전일({quoteDate}) 시세입니다."
        ),
        "faq_extra": (
            "리니지W는 왜 서버가 4개만 나오나요?",
            "이 페이지에는 확인 시점에 아이디팜 최저가 매물이 잡힌 서버만 실었습니다. 매물이 없거나 단가 기준이 맞지 않는 서버는 "
            "표에 넣지 않고, 각 사이트 링크에서 직접 확인하도록 남겼습니다."
        ),
    },
    "aion2": {
        "title_srv": ["시엘", "오다르", "월드거래소"],
        "h1": "아이온2 키나 시세, 서버·종족별로",
        "intro": (
            "아이온2는 1,000만 키나당 단가로 거래되고, 천족·마족 진영에 따라 같은 서버라도 시세가 갈립니다. "
            "표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, 가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. "
            "월드거래소(천족)·시엘·이슈타르는 천족, 월드거래소(마족)·오다르·울고른·콰이링은 마족입니다."
        ),
        "insight": (
            "아이온2는 아이템매니아가 100만 키나 기준 평균 시세를 공개해, 이를 1,000만 키나당으로 환산해 비교했습니다. "
            "아이디팜의 ‘서버전체’는 종족을 지정하지 않는 매물이라 같은 줄에서 비교하지 않았습니다. "
            "같은 마족 서버라도 오다르와 울고른처럼 값이 갈리니, 종족을 먼저 고르고 서버를 비교하세요."
        ),
        "read": (
            "모든 행이 1,000만 키나당 단가입니다. 아이템매니아 값은 100만 키나 기준 평균을 열 배로 환산한 값이고, "
            "최저가를 공개하지 않아 ‘평균가 대비’로 표시했습니다. 아이템매니아 값은 전일({quoteDate}) 시세입니다."
        ),
        "faq_extra": (
            "아이온2 키나는 천족과 마족 중 어디가 싼가요?",
            "표 기준으로는 같은 서버라도 진영에 따라 단가가 다릅니다. 예를 들어 월드거래소는 천족·마족 값이 거의 같지만 "
            "오다르(마족)와 이슈타르(천족)는 차이가 납니다. 캐릭터 진영에서만 쓸 수 있으니 진영별 값을 따로 보세요."
        ),
    },
    "lostark": {
        "title_srv": ["카단", "실리안", "루페온"],
        "h1": "로스트아크 골드 시세, 서버별로",
        "intro": (
            "로스트아크는 1만 골드당 단가로 거래됩니다. 표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, "
            "가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. 아이디팜 ‘서버전체’는 지정 서버보다 단가가 낮고, "
            "루페온은 아이템매니아에만 시세가 있습니다."
        ),
        "insight": (
            "로스트아크는 골드를 거래소에서 사고팔 수 있어 시세가 비교적 촘촘하게 형성됩니다. "
            "아이디팜 서버전체(444원)와 지정 서버(590원대)의 차이는 ‘어느 서버로 받을지’를 포기하는 대신 얻는 할인입니다. "
            "크로스 서버 거래가 된다면 서버전체가 유리하고, 특정 서버 골드가 필요하면 지정 서버 값을 보세요."
        ),
        "read": (
            "모든 행이 1만 골드당 단가입니다. 아이템매니아는 10만 골드 기준 평균을 1만 골드당으로 환산했고, "
            "최저가를 공개하지 않아 ‘평균가 대비’로 비교합니다. 아이템매니아 값은 전일({quoteDate}) 시세입니다."
        ),
        "faq_extra": (
            "로스트아크 골드는 서버 상관없이 살 수 있나요?",
            "거래 방식에 따라 다릅니다. 아이디팜의 ‘서버전체’ 매물은 서버를 지정하지 않고 받는 조건이라 단가가 낮고, "
            "지정 서버 매물은 원하는 서버로 받는 대신 단가가 높습니다. 거래 전에 어느 방식인지 확인하세요."
        ),
    },
    "dungeon-fighter": {
        "title_srv": ["카인", "디레지에", "통합서버"],
        "h1": "던전앤파이터 골드 시세, 서버별로",
        "intro": (
            "던전앤파이터는 100만 골드당 단가로 거래됩니다. 표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, "
            "가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. 카인·통합서버는 두 사이트 모두 값을 공개해 같은 기준(최저가)으로 비교했고, "
            "디레지에는 아이템매니아에만 시세가 있습니다."
        ),
        "insight": (
            "던전앤파이터는 아이템매니아가 최저가와 평균을 함께 공개하는 몇 안 되는 게임이라 ‘최저가 대 최저가’로 정확히 비교됩니다. "
            "그래서 표의 배지를 다른 게임처럼 ‘평균가 대비’가 아니라 ‘아이디팜 최저 / 아이템매니아 최저’로 붙였습니다. "
            "통합서버는 아이디팜 매물이 최소 3만 5,000원대라 소액 구매에 불리합니다."
        ),
        "read": (
            "모든 행이 100만 골드당 단가입니다. 두 사이트 모두 최저가를 공개한 행은 같은 기준으로 비교하고, "
            "그렇지 않은 행은 비워 두었습니다. 아이템매니아 값은 전일({quoteDate}) 시세입니다."
        ),
        "faq_extra": (
            "던전앤파이터 골드는 어느 사이트가 더 싼가요?",
            "표 기준으로 카인·통합서버 모두 아이템매니아 최저가가 아이디팜 최저가보다 낮습니다. 다만 최소 구매 금액과 "
            "매물 수량이 달라서, 실제 결제 금액은 수량을 넣어 각 사이트에서 확인해야 합니다."
        ),
    },
    "odin": {
        "title_srv": ["로키8", "에기르2", "오딘4"],
        "h1": "오딘 다이아 시세, 서버별로",
        "intro": (
            "오딘: 발할라 라이징은 1만 다이아당 단가로 거래됩니다. 표 기준으로 가장 낮은 쪽은 {cheapSrv} {cheapPrice}원, "
            "가장 높은 쪽은 {priceySrv} {priceyPrice}원{priceyTie}입니다. 아이템매니아는 이 게임을 1,000 게임머니 기준 평균으로만 공개해 "
            "1만 다이아당으로 환산했습니다."
        ),
        "insight": (
            "오딘은 최소 구매 금액이 3만 7,000원부터 10만 원대까지 서버별로 크게 벌어집니다. "
            "단가가 가장 낮은 서버가 최소 구매는 더 클 수 있으니, 필요한 다이아 양을 먼저 정하고 총액으로 비교하는 편이 정확합니다. "
            "단위가 맞지 않는 매물(1,000만 원 단가, 2,000 다이아 2만 원 등)은 표에서 제외했습니다."
        ),
        "read": (
            "모든 행이 1만 다이아당 단가입니다. 아이템매니아는 1,000 게임머니 기준 평균을 열 배로 환산한 값이고, "
            "최저가를 공개하지 않아 ‘평균가 대비’로 비교합니다. 아이템매니아 값은 전일({quoteDate}) 시세입니다."
        ),
        "faq_extra": (
            "오딘 다이아 시세 표에 왜 서버가 4개만 나오나요?",
            "단가 기준이 맞지 않는 매물(예: 1만 다이아당 1,000만 원, 2,000 다이아 2만 원)은 비교를 흐리므로 표에서 뺐습니다. "
            "확인 시점에 정상 단가로 잡힌 서버만 싣고, 나머지는 각 사이트 링크에서 직접 확인하도록 했습니다."
        ),
    },
}

GEAR = [
    ("게이밍 마우스", "로지텍 G102IC 2세대 LIGHTSYNC 유선 마우스, 블랙", "23,150원", "", "https://link.coupang.com/a/jrR0RUVP08"),
    ("기계식 키보드", "앱코 3모드 퀵스압 유무선 기계식 키보드, 마일드 블루, A108K", "66,000원", "정가 185,000원", "https://link.coupang.com/a/jrR3ArpuiO"),
    ("게이밍 헤드셋", "앱코 가상 7.1 RGB 노이즈 캔슬링 게이밍 헤드셋, 화이트, H58", "18,900원", "", "https://link.coupang.com/a/jrR5KArg8i"),
    ("마우스 패드", "스틸시리즈 Qck Large 게이밍 마우스 패드, 블랙", "21,100원", "", "https://link.coupang.com/a/jr8WYcLKK".replace("jr8", "jr8")),
]
GEAR[3] = ("마우스 패드", "스틸시리즈 Qck Large 게이밍 마우스 패드, 블랙", "21,100원", "", "https://link.coupang.com/a/jrR8WYcLKK")


# ── helpers ────────────────────────────────────────────────────────────────
def e(s):
    return html.escape("" if s is None else str(s), quote=True)


def fmt(n):
    if n is None:
        return "—"
    return f"{int(n):,}"


def tpl(text, tokens):
    out = text
    for k, v in tokens.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def price_of(s):
    if s.get("idfarm"):
        return s["idfarm"]["price"]
    return s["itemmania"]["price"]


def compare(s):
    if not s.get("idfarm") or not s.get("itemmania"):
        return None
    a = s["idfarm"]["price"]
    b = s["itemmania"]["price"]
    diff = a - b
    winner = "im" if diff > 0 else ("idf" if diff < 0 else "same")
    like = s["itemmania"].get("basis") == "min"
    return {"diff": diff, "abs": abs(diff), "winner": winner, "like": like}


def head_row(g):
    rows = g.get("servers") or []
    both = [s for s in rows if s.get("idfarm") and s.get("itemmania")]
    pool = both if both else [s for s in rows if s.get("idfarm")]
    if not pool:
        pool = [s for s in rows if s.get("itemmania")]
    pick = None
    for s in pool:
        if pick is None or price_of(s) < price_of(pick):
            pick = s
    return pick


def sorted_rows(g):
    return sorted(g.get("servers") or [], key=price_of)


def facts(g):
    rows = sorted_rows(g)
    cheap = rows[0] if rows else None
    pricey = rows[-1] if rows else None
    both_min = [s for s in rows if s.get("idfarm") and s.get("itemmania") and s["itemmania"].get("basis") == "min"]
    both_avg = [s for s in rows if s.get("idfarm") and s.get("itemmania") and s["itemmania"].get("basis") != "min"]
    idf_win = sum(1 for s in both_min if compare(s)["winner"] == "idf")
    im_win = sum(1 for s in both_min if compare(s)["winner"] == "im")
    same = sum(1 for s in both_min if compare(s)["winner"] == "same")
    min_orders = [(s["idfarm"]["minOrder"], s["server"]) for s in rows if s.get("idfarm") and s["idfarm"].get("minOrder")]
    min_order = min(min_orders)[0] if min_orders else None
    min_order_srv = min(min_orders)[1] if min_orders else "—"
    maxp = price_of(pricey) if pricey else None
    ties = sum(1 for s in rows if price_of(s) == maxp) if maxp is not None else 0
    return {
        "cheapSrv": cheap["server"] if cheap else "—",
        "cheapPrice": fmt(price_of(cheap)) if cheap else "—",
        "cheapUnit": cheap["unit"] if cheap else g.get("money", ""),
        "priceySrv": pricey["server"] if pricey else "—",
        "priceyPrice": fmt(price_of(pricey)) if pricey else "—",
        "priceyTie": ("" if ties <= 1 else f" (같은 값 {ties}곳)"),
        "gap": fmt(abs(price_of(cheap) - price_of(pricey))) if cheap and pricey else "—",
        "nSrv": len(rows),
        "idfWin": idf_win,
        "imWin": im_win,
        "same": same,
        "bothMin": len(both_min),
        "bothAvg": len(both_avg),
        "minOrder": fmt(min_order) if min_order else "—",
        "minOrderSrv": min_order_srv,
    }


def badge(c):
    if not c:
        return ""
    if c["like"]:
        txt = {"im": "아이템매니아 최저", "idf": "아이디팜 최저"}.get(c["winner"], "동일")
        cls = c["winner"]
    else:
        txt = {"im": "아이템매니아가 쌈", "idf": "아이디팜이 쌈"}.get(c["winner"], "동일")
        cls = "same" if c["winner"] == "same" else "mixed"
    return f'<span class="cmp-badge {cls}">{txt}</span>'


def diff_html(c):
    if not c:
        return ""
    if c["winner"] == "same":
        return '<span class="cmp-diff">차이 없음</span>'
    base = "" if c["like"] else ' <span class="cmp-diff small">평균가 대비</span>'
    return f'<span class="cmp-diff">{fmt(c["abs"])}원 차{base}</span>'


def idf_cell(s):
    if not s.get("idfarm"):
        return '<td class="num"><span class="none">—</span></td>'
    i = s["idfarm"]
    mo = "" if i.get("minOrder") in (None, "") else f'<span class="mo">최소 {fmt(i["minOrder"])}원</span>'
    return f'<td class="num"><strong>{fmt(i["price"])}원</strong><span class="unit">{e(s["unit"])}당</span>{mo}</td>'


def im_cell(s):
    if not s.get("itemmania"):
        return '<td class="num"><span class="none">—</span></td>'
    im = s["itemmania"]
    word = "최저" if im.get("basis") == "min" else "평균"
    raw = ""
    r = im.get("raw") or {}
    if r.get("unit"):
        rv = r.get("min") if (im.get("basis") == "min" and r.get("min")) else r.get("avg")
        if rv:
            raw = f'<span class="rawu">{e(r["unit"])} {fmt(rv)}원 기준</span>'
    return (f'<td class="num"><strong>{fmt(im["price"])}원</strong>'
            f'<span class="basis {"min" if im.get("basis") == "min" else "avg"}">{word}</span>'
            f'<span class="unit">{e(s["unit"])}당</span>{raw}</td>')


def note_items(note):
    if not note:
        return []
    if isinstance(note, list):
        return [str(x).strip() for x in note if str(x).strip()]
    return [x.strip() for x in re.split(r"\n+", str(note)) if x.strip()]


def note_html(note):
    """prices.json의 note(배열 또는 줄바꿈 문자열)를 짧은 불릿 목록으로 그린다."""
    items = note_items(note)
    if not items:
        return ""
    lis = "".join(f"<li>{e(x)}</li>" for x in items)
    return ('<div class="note"><span class="note-title">📌 이 게임 시세, 이렇게 읽으세요</span>'
            f'<ul>{lis}</ul></div>')


def table_rows_html(g):
    head = head_row(g)
    out = []
    for s in sorted_rows(g):
        c = compare(s)
        best = "best" if (head is not None and s is head and c and c["winner"] != "same") else ""
        if c:
            cmp = f'<div class="cmp-row">{badge(c)}{diff_html(c)}</div>'
        else:
            cmp = '<span class="none">' + ("아이템매니아 시세 없음" if s.get("idfarm") else "아이디팜 매물 없음") + '</span>'
        out.append(
            f'<tr data-srv="{e(s["server"])}" class="{best}">'
            f'<td class="srv">{e(s["server"])}</td>{idf_cell(s)}{im_cell(s)}'
            f'<td class="cmp">{cmp}</td></tr>'
        )
    return "\n".join(out)


def card_rows_html(g):
    out = []
    for s in sorted_rows(g):
        c = compare(s)
        if s.get("idfarm"):
            left = ('<span class="pcell"><span class="lb">아이디팜 최저가</span>'
                    f'<span class="vl">{fmt(s["idfarm"]["price"])}원</span></span>')
        else:
            left = '<span class="pcell"><span class="lb">아이디팜</span><span class="vl none-v">매물 없음</span></span>'
        if s.get("itemmania"):
            word = "최저" if s["itemmania"].get("basis") == "min" else "평균"
            right = (f'<span class="pcell"><span class="lb">아이템매니아 {word}</span>'
                     f'<span class="vl">{fmt(s["itemmania"]["price"])}원</span></span>')
        else:
            right = '<span class="pcell"><span class="lb">아이템매니아</span><span class="vl none-v">시세 없음</span></span>'
        foot = f'{e(s["unit"])}당'
        if s.get("idfarm") and s["idfarm"].get("minOrder"):
            foot += f' · 최소 {fmt(s["idfarm"]["minOrder"])}원'
        r = (s.get("itemmania") or {}).get("raw") or {}
        if r.get("unit"):
            rv = r.get("min") if (s["itemmania"].get("basis") == "min" and r.get("min")) else r.get("avg")
            if rv:
                foot += f' · 아이템마니아 {e(r["unit"])} {fmt(rv)}원'.replace("아이템마니아", "아이템매니아")
        out.append(
            f'<div class="p-row" data-srv="{e(s["server"])}">'
            f'<div class="top"><span class="sv">{e(s["server"])}</span>'
            + (f'<div class="cmp-row">{badge(c)}</div>' if c else "") +
            f'</div><div class="prices">{left}{right}</div>'
            f'<div class="foot">' + (diff_html(c) + " · " if c else "") + foot + '</div></div>'
        )
    return "\n".join(out)


def highlights_html(g):
    r = head_row(g)
    out = []
    if r and r.get("idfarm"):
        out.append('<div class="hl"><span class="k">아이디팜 최저가</span>'
                   f'<span class="v"><em>{fmt(r["idfarm"]["price"])}원</em> / {e(r["unit"])}당'
                   f'<span class="sub">{e(r["server"])} 서버</span></span></div>')
    if r and r.get("itemmania"):
        word = "최저가" if r["itemmania"].get("basis") == "min" else "평균가"
        out.append(f'<div class="hl"><span class="k">아이템매니아 {word}</span>'
                   f'<span class="v"><em>{fmt(r["itemmania"]["price"])}원</em> / {e(r["unit"])}당'
                   f'<span class="sub">{e(r["server"])} · 전일 시세</span></span></div>')
    mo = [(s["idfarm"]["minOrder"], s["server"]) for s in (g.get("servers") or []) if s.get("idfarm") and s["idfarm"].get("minOrder")]
    if mo:
        m = min(mo)
        out.append('<div class="hl"><span class="k">가장 적게 사는 금액</span>'
                   f'<span class="v"><em>{fmt(m[0])}원</em><span class="sub">{e(m[1])} · 아이디팜 최소 구매</span></span></div>')
    out.append('<div class="hl"><span class="k">표에 실린 서버</span>'
               f'<span class="v"><em>{len(g.get("servers") or [])}개</em><span class="sub">확인된 서버만</span></span></div>')
    return "\n        ".join(out)


# ── CSS ───────────────────────────────────────────────────────────────────
CSS = """
  /* ── 게임별 서버별 시세 페이지 ─────────────────────────── */
  #priceApp{--ink-3:#636A72}
  @media (prefers-color-scheme:dark){ #priceApp{--ink-3:#9AA2AA} }
  .ph-wrap{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin:10px 0 0}
  .stamp{display:inline-flex;align-items:center;gap:7px;font-size:12.5px;font-weight:700;color:var(--brand-ink);background:var(--brand-soft);border-radius:999px;padding:6px 13px;font-variant-numeric:tabular-nums;line-height:1.6}
  .stamp .dot{width:7px;height:7px;border-radius:50%;background:var(--brand);flex:none}
  .stamp.muted{color:var(--ink-2);background:var(--surface-2);font-weight:600}
  .stamp.age{color:var(--warn);background:var(--warn-bg);font-weight:700}
  .crumbs{display:flex;flex-wrap:wrap;align-items:center;gap:5px;font-size:12.5px;color:var(--ink-3);margin:16px 0 0;line-height:1.7}
  .crumbs a{color:var(--ink-2);text-decoration:none;font-weight:600}
  .crumbs a:hover{color:var(--brand-ink);text-decoration:underline}
  .crumbs .sep{color:var(--line-strong)}

  .highlights{display:grid;grid-template-columns:repeat(auto-fit,minmax(172px,1fr));gap:10px;margin:24px 0 6px}
  .hl{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:13px 15px;line-height:1.65;box-shadow:var(--shadow)}
  .hl .k{display:block;font-size:12.5px;font-weight:800;color:var(--ink-3);letter-spacing:.02em;margin-bottom:3px}
  .hl .v{font-size:17px;font-weight:850;color:var(--ink);font-variant-numeric:tabular-nums;letter-spacing:-.02em}
  .hl .v em{font-style:normal;color:var(--brand-ink)}
  .hl .v .sub{display:block;font-size:13px;font-weight:600;color:var(--ink-3);margin-top:2px;letter-spacing:0;font-weight:600}

  .tools{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:22px 0 14px}
  .search{position:relative;flex:1 1 240px;min-width:0}
  .search input{width:100%;font:inherit;font-size:15px;color:var(--ink);background:var(--surface);border:1px solid var(--line-strong);border-radius:12px;padding:12px 14px 12px 40px;line-height:1.5}
  .search input::placeholder{color:var(--ink-3)}
  .search input:focus{border-color:var(--brand);outline:none;box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 16%,transparent)}
  .search .ico{position:absolute;left:14px;top:50%;transform:translateY(-50%);width:16px;height:16px;color:var(--ink-3);pointer-events:none}
  .count{font-size:13px;font-weight:700;color:var(--ink-3);font-variant-numeric:tabular-nums;white-space:nowrap}

  .panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:20px 22px;box-shadow:var(--shadow);margin-top:4px}
  .panel-head{display:flex;flex-wrap:wrap;align-items:center;gap:8px 10px;margin-bottom:2px}
  .panel-head h2{font-size:21px;margin:0;letter-spacing:-.035em;line-height:1.35}
  .badge{font-size:11.5px;font-weight:800;color:var(--tag-game);background:var(--tag-game-bg);border-radius:999px;padding:3px 9px;line-height:1.6}
  .panel .meta{font-size:13.5px;color:var(--ink-3);margin:4px 0 16px;line-height:1.75;font-variant-numeric:tabular-nums}

  .p-table{width:100%;border-collapse:collapse;font-size:14.5px;table-layout:fixed}
  .p-table th,.p-table td{padding:11px 9px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
  .p-table th{font-size:13px;color:var(--ink-3);font-weight:800;background:var(--surface-2);letter-spacing:.01em;line-height:1.5}
  .p-table th .src{display:block;font-size:11.5px;font-weight:700;color:var(--ink-3);letter-spacing:0}
  .p-table th.num,.p-table td.num{text-align:right}
  .p-table td{color:var(--ink-2)}
  .p-table td.srv{font-weight:700;color:var(--ink);line-height:1.5;overflow-wrap:anywhere}
  .p-table td.num{font-variant-numeric:tabular-nums;line-height:1.5}
  .p-table td.num strong{font-size:16px;color:var(--ink);font-weight:850;letter-spacing:-.02em;white-space:nowrap}
  .p-table td .unit{display:block;font-size:12.5px;color:var(--ink-3);font-weight:600}
  .p-table td .mo{display:block;font-size:12.5px;color:var(--ink-3);font-weight:600}
  .p-table td .rawu{display:block;font-size:12px;color:var(--ink-3);font-weight:600;margin-top:1px}
  .p-table td .basis{display:inline-block;font-size:11.5px;font-weight:800;border-radius:6px;padding:1px 6px;line-height:1.6;margin-left:5px;vertical-align:2px}
  .basis.min{color:#fff;background:var(--brand)}
  .basis.avg{color:var(--tag-tax);background:var(--tag-tax-bg)}
  .p-table tr.best td{background:color-mix(in srgb,var(--brand) 7%,var(--surface))}
  .p-table tr:last-child td{border-bottom:0}
  .p-table th:nth-child(1){width:24%}
  .p-table th:nth-child(2){width:26%}
  .p-table th:nth-child(3){width:27%}
  .p-table th:nth-child(4){width:23%}
  .none{color:var(--ink-3);font-size:13px}

  .cmp-row{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
  .cmp-badge{font-size:11.5px;font-weight:800;border-radius:6px;padding:2px 7px;line-height:1.6;white-space:nowrap}
  .cmp-badge.idf{color:#fff;background:var(--brand)}
  .cmp-badge.im{color:#fff;background:#3d5aa8}
  .cmp-badge.same{color:var(--tag-tax);background:var(--tag-tax-bg)}
  .cmp-badge.mixed{color:var(--ink-2);background:var(--surface-2);border:1px solid var(--line)}
  .cmp-diff{font-size:12.5px;font-weight:800;color:var(--ink-2);font-variant-numeric:tabular-nums}
  .cmp-diff.small{font-weight:600;color:var(--ink-3)}

  .p-rows{display:none}
  .p-row{border:1px solid var(--line);border-radius:12px;padding:13px 14px;margin-bottom:10px;line-height:1.55}
  .p-row .top{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
  .p-row .sv{font-size:15.5px;font-weight:800;color:var(--ink);letter-spacing:-.02em}
  .p-row .prices{display:flex;gap:12px;margin-top:8px}
  .p-row .pcell{flex:1 1 0;min-width:0}
  .p-row .pcell .lb{display:block;font-size:12px;font-weight:800;color:var(--ink-3);letter-spacing:.01em}
  .p-row .pcell .vl{font-size:16.5px;font-weight:850;color:var(--ink);font-variant-numeric:tabular-nums;letter-spacing:-.02em;white-space:nowrap}
  .p-row .pcell .none-v{font-size:13px;font-weight:600;color:var(--ink-3)}
  .p-row .foot{font-size:13px;color:var(--ink-3);margin-top:7px;font-variant-numeric:tabular-nums;line-height:1.65}
  [hidden]{display:none !important}

  .actions{display:flex;flex-wrap:wrap;gap:9px;margin:18px 0 0}
  .btn-idfarm{display:inline-flex;align-items:center;gap:7px;background:var(--brand);color:#fff;text-decoration:none;font-weight:800;font-size:15px;padding:13px 18px;border-radius:12px;line-height:1.4}
  .btn-idfarm:hover{background:var(--brand-ink);color:#fff}
  .btn-itemmania{display:inline-flex;align-items:center;gap:7px;background:#2f4a94;color:#fff;text-decoration:none;font-weight:800;font-size:15px;padding:13px 18px;border-radius:12px;line-height:1.4}
  .btn-itemmania:hover{background:#233a78;color:#fff}
  .btn-ghost{display:inline-flex;align-items:center;gap:6px;background:var(--surface-2);color:var(--ink);text-decoration:none;font-weight:700;font-size:14px;padding:12px 15px;border-radius:12px;border:1px solid var(--line);line-height:1.4}
  .btn-ghost:hover{border-color:var(--line-strong);color:var(--brand-ink)}

  .prose{max-width:760px}
  .prose p{color:var(--ink-2);font-size:15.5px;line-height:1.86;margin:0 0 16px;word-break:keep-all}
  .prose h2{font-size:21px;letter-spacing:-.035em;margin:34px 0 12px;font-weight:820;line-height:1.35}
  .prose h3{font-size:17px;margin:26px 0 8px;font-weight:800;letter-spacing:-.02em}
  .prose ul{padding-left:20px;color:var(--ink-2);line-height:1.86;margin:0 0 16px}
  .prose li{margin:0 0 8px;word-break:keep-all}
  .prose b{color:var(--ink)}
  .note{margin:16px 0 14px;background:var(--surface-2);border:1px solid var(--line);border-radius:14px;padding:14px 16px 15px}
  .note .note-title{display:block;font-size:13.5px;font-weight:800;color:var(--brand-ink);letter-spacing:.01em;line-height:1.5;margin:0 0 8px}
  .note ul{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
  .note li{position:relative;padding-left:17px;font-size:15px;line-height:1.8;color:var(--ink-2);margin:0;word-break:keep-all}
  .note li::before{content:"";position:absolute;left:2px;top:.74em;width:6px;height:6px;border-radius:50%;background:var(--brand)}
  .note p{margin:0;font-size:15px;line-height:1.8;color:var(--ink-2);word-break:keep-all}
  .checked{font-size:13px;color:var(--ink-3);margin:14px 0 0;line-height:1.75;font-variant-numeric:tabular-nums}
  .checked a{font-weight:700}
  .sponsor-note,.prose .sponsor-note{font-size:13.5px;color:var(--ink-3);margin:12px 0 0;line-height:1.78;word-break:keep-all}
  .faq-item{border-top:1px solid var(--line);padding:16px 0 4px}
  .faq-item:first-of-type{border-top:0;padding-top:0}
  .faq-item h3{margin:0 0 6px}
  .faq-item p{margin:0 0 12px}

  .others{display:grid;grid-template-columns:repeat(auto-fill,minmax(168px,1fr));gap:9px;margin:8px 0 0}
  .other{display:flex;flex-direction:column;gap:2px;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:11px 13px;text-decoration:none;color:inherit;line-height:1.5}
  .other:hover{border-color:var(--line-strong);color:inherit}
  .other .nm{font-size:14px;font-weight:800;letter-spacing:-.02em}
  .other .mn{font-size:11.5px;color:var(--ink-3);font-weight:600}

  .gear{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:8px 0 4px}
  @media (max-width:900px){.gear{grid-template-columns:repeat(2,1fr)}}
  @media (max-width:430px){.gear{grid-template-columns:1fr}}
  .gear-card{display:flex;flex-direction:column;background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:15px 16px;text-decoration:none;color:inherit}
  .gear-card:hover{border-color:var(--line-strong);color:inherit}
  .gear-card .kind{font-size:11.5px;font-weight:800;color:var(--tag-gear);background:var(--tag-gear-bg);border-radius:999px;padding:2px 9px;align-self:flex-start;line-height:1.7;margin-bottom:8px}
  .gear-card .nm{font-size:14.5px;font-weight:800;line-height:1.5;letter-spacing:-.02em;color:var(--ink);word-break:keep-all}
  .gear-card .pr{margin-top:7px;font-size:16px;font-weight:850;color:var(--brand-ink);font-variant-numeric:tabular-nums}
  .gear-card .pr em{font-style:normal;font-size:12px;font-weight:700;color:var(--ink-3);margin-left:4px}
  .gear-card .go{margin-top:10px;font-size:12.5px;font-weight:700;color:var(--ink-3)}
  .ad-note{font-size:12.5px;color:var(--ink-3);margin:12px 0 0;line-height:1.8}

  @media (max-width:560px){
    .panel{padding:16px 14px}
    .panel-head h2{font-size:19px}
    .p-table{display:none}
    .p-rows{display:block}
    .highlights{grid-template-columns:1fr 1fr;gap:8px}
    .hl{padding:11px 12px}
    .hl .v{font-size:15.5px}
    .hero{padding-top:30px}
    .prose p{font-size:15px;line-height:1.85}
    .note{padding:13px 14px 14px}
    .note li,.note p{font-size:14.5px;line-height:1.8}
  }
  @media (max-width:400px){.highlights{grid-template-columns:1fr}}
"""

# ── 클라이언트 하이드레이션(표를 prices.json 최신값으로 다시 그림) ─────────
JS = """
(function () {
  var app = document.getElementById('priceApp');
  var gid = app && app.getAttribute('data-game');
  if (!gid) return;
  var qEl = document.getElementById('q');
  var tableBody = document.getElementById('priceTableBody');
  var rowsEl = document.getElementById('priceRows');
  var hlEl = document.getElementById('highlights');
  var stampText = document.getElementById('stampText');
  var metaLine = document.getElementById('metaLine');
  var checkedLine = document.getElementById('checkedLine');
  var emptyEl = document.getElementById('emptyRow');
  var countEl = document.getElementById('srvCount');

  function fmt(n) { return Number(n).toLocaleString('ko-KR'); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function priceOf(s) { return s.idfarm ? s.idfarm.price : s.itemmania.price; }
  function compare(s) {
    if (!s.idfarm || !s.itemmania) return null;
    var a = s.idfarm.price, b = s.itemmania.price, diff = a - b;
    return { abs: Math.abs(diff), winner: diff > 0 ? 'im' : (diff < 0 ? 'idf' : 'same'),
             like: s.itemmania.basis === 'min' };
  }
  function badge(c) {
    if (!c) return '';
    var txt, cls = c.winner;
    if (c.like) {
      txt = c.winner === 'im' ? '아이템매니아 최저' : (c.winner === 'idf' ? '아이디팜 최저' : '동일');
    } else {
      txt = c.winner === 'im' ? '아이템매니아가 쌈' : (c.winner === 'idf' ? '아이디팜이 쌈' : '동일');
      cls = c.winner === 'same' ? 'same' : 'mixed';
    }
    return '<span class="cmp-badge ' + cls + '">' + txt + '</span>';
  }
  function diffHTML(c) {
    if (!c) return '';
    if (c.winner === 'same') return '<span class="cmp-diff">차이 없음</span>';
    var base = c.like ? '' : ' <span class="cmp-diff small">평균가 대비</span>';
    return '<span class="cmp-diff">' + fmt(c.abs) + '원 차' + base + '</span>';
  }
  function headRow(g) {
    var pool = [], rows = g.servers || [];
    rows.forEach(function (s) { if (s.idfarm && s.itemmania) pool.push(s); });
    if (!pool.length) rows.forEach(function (s) { if (s.idfarm) pool.push(s); });
    if (!pool.length) rows.forEach(function (s) { if (s.itemmania) pool.push(s); });
    var pick = null;
    pool.forEach(function (s) { if (!pick || priceOf(s) < priceOf(pick)) pick = s; });
    return pick;
  }
  function sorted(g) {
    return (g.servers || []).slice().sort(function (a, b) { return priceOf(a) - priceOf(b); });
  }
  function idfCell(s) {
    if (!s.idfarm) return '<td class="num"><span class="none">—</span></td>';
    var i = s.idfarm;
    var mo = (i.minOrder === null || i.minOrder === undefined) ? '' : '<span class="mo">최소 ' + fmt(i.minOrder) + '원</span>';
    return '<td class="num"><strong>' + fmt(i.price) + '원</strong><span class="unit">' + esc(s.unit) + '당</span>' + mo + '</td>';
  }
  function imCell(s) {
    if (!s.itemmania) return '<td class="num"><span class="none">—</span></td>';
    var im = s.itemmania;
    var word = im.basis === 'min' ? '최저' : '평균';
    var raw = '';
    if (im.raw && im.raw.unit) {
      var rv = (im.basis === 'min' && im.raw.min) ? im.raw.min : im.raw.avg;
      if (rv) raw = '<span class="rawu">' + esc(im.raw.unit) + ' ' + fmt(rv) + '원 기준</span>';
    }
    return '<td class="num"><strong>' + fmt(im.price) + '원</strong><span class="basis ' + (im.basis === 'min' ? 'min' : 'avg') + '">' + word + '</span>' +
      '<span class="unit">' + esc(s.unit) + '당</span>' + raw + '</td>';
  }
  function render(g) {
    var rows = sorted(g), head = headRow(g);
    tableBody.innerHTML = rows.map(function (s) {
      var c = compare(s);
      var best = (head === s && c && c.winner !== 'same') ? 'best' : '';
      var cmp = c ? '<div class="cmp-row">' + badge(c) + diffHTML(c) + '</div>'
                  : '<span class="none">' + (s.idfarm ? '아이템매니아 시세 없음' : '아이디팜 매물 없음') + '</span>';
      return '<tr data-srv="' + esc(s.server) + '" class="' + best + '"><td class="srv">' + esc(s.server) + '</td>' +
        idfCell(s) + imCell(s) + '<td class="cmp">' + cmp + '</td></tr>';
    }).join('');

    rowsEl.innerHTML = rows.map(function (s) {
      var c = compare(s);
      var left = s.idfarm
        ? '<span class="pcell"><span class="lb">아이디팜 최저가</span><span class="vl">' + fmt(s.idfarm.price) + '원</span></span>'
        : '<span class="pcell"><span class="lb">아이디팜</span><span class="vl none-v">매물 없음</span></span>';
      var right = s.itemmania
        ? '<span class="pcell"><span class="lb">아이템매니아 ' + (s.itemmania.basis === 'min' ? '최저' : '평균') + '</span><span class="vl">' + fmt(s.itemmania.price) + '원</span></span>'
        : '<span class="pcell"><span class="lb">아이템매니아</span><span class="vl none-v">시세 없음</span></span>';
      var foot = esc(s.unit) + '당';
      if (s.idfarm && s.idfarm.minOrder) foot += ' · 최소 ' + fmt(s.idfarm.minOrder) + '원';
      if (s.itemmania && s.itemmania.raw && s.itemmania.raw.unit) {
        var rv = (s.itemmania.basis === 'min' && s.itemmania.raw.min) ? s.itemmania.raw.min : s.itemmania.raw.avg;
        if (rv) foot += ' · 아이템매니아 ' + esc(s.itemmania.raw.unit) + ' ' + fmt(rv) + '원';
      }
      return '<div class="p-row" data-srv="' + esc(s.server) + '">' +
        '<div class="top"><span class="sv">' + esc(s.server) + '</span>' + (c ? '<div class="cmp-row">' + badge(c) + '</div>' : '') + '</div>' +
        '<div class="prices">' + left + right + '</div>' +
        '<div class="foot">' + (c ? diffHTML(c) + ' · ' : '') + foot + '</div></div>';
    }).join('');

    var hl = '';
    if (head && head.idfarm) {
      hl += '<div class="hl"><span class="k">아이디팜 최저가</span><span class="v"><em>' + fmt(head.idfarm.price) + '원</em> / ' + esc(head.unit) + '당<span class="sub">' + esc(head.server) + ' 서버</span></span></div>';
    }
    if (head && head.itemmania) {
      hl += '<div class="hl"><span class="k">아이템매니아 ' + (head.itemmania.basis === 'min' ? '최저가' : '평균가') + '</span><span class="v"><em>' + fmt(head.itemmania.price) + '원</em> / ' + esc(head.unit) + '당<span class="sub">' + esc(head.server) + ' · 전일 시세</span></span></div>';
    }
    var mo = null, moSrv = '';
    (g.servers || []).forEach(function (s) {
      if (s.idfarm && s.idfarm.minOrder != null && (mo === null || s.idfarm.minOrder < mo)) { mo = s.idfarm.minOrder; moSrv = s.server; }
    });
    if (mo !== null) {
      hl += '<div class="hl"><span class="k">가장 적게 사는 금액</span><span class="v"><em>' + fmt(mo) + '원</em><span class="sub">' + esc(moSrv) + ' · 아이디팜 최소 구매</span></span></div>';
    }
    hl += '<div class="hl"><span class="k">표에 실린 서버</span><span class="v"><em>' + rows.length + '개</em><span class="sub">확인된 서버만</span></span></div>';
    hlEl.innerHTML = hl;
    if (countEl) countEl.textContent = rows.length + '개 서버';
    applyFilter();
  }
  function applyFilter() {
    var q = (qEl && qEl.value || '').trim().toLowerCase();
    var trs = document.querySelectorAll('#priceTableBody tr');
    var cards = document.querySelectorAll('#priceRows .p-row');
    var shown = 0;
    Array.prototype.forEach.call(trs, function (el) {
      var hit = !q || (el.getAttribute('data-srv') || '').toLowerCase().indexOf(q) >= 0;
      el.hidden = !hit;
      if (hit) shown++;
    });
    Array.prototype.forEach.call(cards, function (el) {
      var hit = !q || (el.getAttribute('data-srv') || '').toLowerCase().indexOf(q) >= 0;
      el.hidden = !hit;
    });
    if (emptyEl) emptyEl.hidden = !(q && shown === 0);
    if (countEl) countEl.textContent = shown + '개 서버';
  }
  if (qEl) qEl.addEventListener('input', applyFilter);

  fetch('../game-deal/prices.json', { cache: 'no-store' })
    .then(function (r) { if (!r.ok) throw new Error('http ' + r.status); return r.json(); })
    .then(function (data) {
      var g = null;
      (data.games || []).forEach(function (x) { if (x.id === gid) g = x; });
      if (!g || !(g.servers || []).length) return;
      render(g);
      if (stampText && (data.updatedLabel || data.updatedAt)) {
        stampText.textContent = (data.updatedLabel || data.updatedAt) + ' 기준 · 마지막 갱신';
      }
      if (metaLine) {
        metaLine.textContent = '서버별 단가 비교 · 아이디팜 확인 ' + ((g.idfarm && g.idfarm.checkedAt) || '') +
          (g.itemmania ? ' / 아이템매니아 ' + (g.itemmania.quoteDate || '') + ' 시세(' + (g.itemmania.checkedAt || '') + ' 확인)' : ' / 아이템매니아 시세 없음');
      }
      if (checkedLine && g.idfarm) {
        checkedLine.innerHTML = '출처: <a href="' + esc(g.idfarm.listUrl) + '" target="_blank" rel="noopener">아이디팜 ' + esc(g.name) + ' 게임머니 페이지</a>' +
          (g.idfarm.partnerUrl ? ' · 파트너스 링크 연결' : ' · 일반 링크') +
          (g.itemmania ? ' / <a href="' + esc(g.itemmania.url) + '" target="_blank" rel="noopener">아이템매니아 ' + esc(g.name) + ' 시세</a> · 제휴 링크 아님' : '');
      }
      app.setAttribute('data-state', 'ready');
    })
    .catch(function () { app.setAttribute('data-state', 'static'); });
})();
"""


def head_block(g, copy, tokens, page_url, meta):
    title = tokens["title"]
    desc = tokens["desc"]
    kw = tokens["keywords"]
    ld = json.dumps(meta, ensure_ascii=False, indent=2)
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="google-adsense-account" content="ca-pub-6994157936075128">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-6994157936075128" crossorigin="anonymous"></script>
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta name="theme-color" content="#0E7A5F">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
<meta name="keywords" content="{e(kw)}">
<link rel="canonical" href="{page_url}">
<meta property="og:site_name" content="{BRAND}">
<meta property="og:type" content="website">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{page_url}">
<meta property="og:image" content="{SITE}/game-deal/og-image.png">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='9' fill='%230E7A5F'/%3E%3Cpath d='M8 22l5-5 3.5 3 6-7' stroke='%23fff' stroke-width='2.8' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<link rel="stylesheet" href="../styles.css">
<style>{CSS}</style>
<script type="application/ld+json">
{ld}
</script>
</head>
<body>
<a class="skip" href="#main">본문으로 바로가기</a>

<header class="site-header">
  <div class="wrap">
    <a class="brand" href="../">
      <span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M8 22l5-5 3.5 3 6-7" stroke="#fff" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
      {BRAND}
    </a>
    <nav class="nav" aria-label="주요 메뉴">
      <a href="../">홈</a>
      <a href="https://dlqudrjs123456-hub.github.io/delivery-calc/">계산기</a>
      <a href="../guides/">가이드</a>
      <a href="./" aria-current="page">게임 정보</a>
      <a href="../about.html" data-hide-sm>소개</a>
    </nav>
  </div>
</header>
"""


FOOTER = f"""
<footer class="site-footer">
  <div class="wrap">
    <div class="footer-grid">
      <div class="footer-brand">
        <a class="brand" href="../">
          <span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M8 22l5-5 3.5 3 6-7" stroke="#fff" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
          {BRAND}
        </a>
        <p>게임머니 시세를 서버별로, 두 거래소를 나란히, 확인 시각과 함께 정리합니다.</p>
      </div>
      <nav class="footer-links" aria-label="사이트 정보">
        <a href="../about.html">소개</a>
        <a href="./">게임 정보</a>
        <a href="prices.html">통합 시세표</a>
        <a href="fee-compare.html">4사 수수료 비교</a>
        <a href="../game-deal/mapleland.html">메이플랜드 환산표</a>
        <a href="../game-deal/lineage-m.html">리니지 시세</a>
        <a href="../game-deal/prices.json">시세 데이터(JSON)</a>
        <a href="../privacy.html">개인정보처리방침</a>
        <a href="../sitemap.xml">사이트맵</a>
      </nav>
    </div>
    <div class="footer-note">
      <p>© 2026 {BRAND}. 운영: 이병건 (사업자등록번호 535-33-01371, 상호 '지금가요') · <a href="mailto:dlqudrjs123456@gmail.com">dlqudrjs123456@gmail.com</a></p>
      <p>게임머니·계정 거래는 19세 이상만 이용할 수 있습니다. 아이디팜 링크는 파트너스 활동의 일부로 수수료를 받을 수 있으며, 거래·결제·보증은 각 사이트에서 이루어집니다.</p>
    </div>
  </div>
</footer>
"""


def build_page(g, data, games, date_pub, date_mod):
    gid = g["id"]
    copy = GAME_COPY[gid]
    f = facts(g)
    others = [x for x in games if x["id"] != gid]
    quote_date = (g.get("itemmania") or {}).get("quoteDate") or (data.get("sources", {}).get("itemmania", {}).get("quoteDate") or "전일")
    tokens = dict(f)
    tokens.update({
        "name": g["name"],
        "money": g["money"],
        "updatedLabel": data.get("updatedLabel", ""),
        "quoteDate": quote_date,
        "unit": f["cheapUnit"],
        "titleSrv": " · ".join(copy["title_srv"]),
    })

    page_url = f"{SITE}/game-info/price-{gid}.html"
    title = copy.get("title") or f'{g["name"]} {g["money"]} 시세 서버별 비교 — {" · ".join(copy["title_srv"])} 아이디팜·아이템매니아 | {BRAND}'

    # 설명문: 대표 서버 수치를 넣어 스니펫·AI 인용에 바로 쓰이게 한다.
    by_name = {s["server"]: s for s in g["servers"]}
    fact_parts = []
    for srv in copy["title_srv"]:
        s = by_name.get(srv)
        if s and s.get("idfarm"):
            fact_parts.append(f'{srv} {fmt(s["idfarm"]["price"])}원')
        elif s and s.get("itemmania"):
            fact_parts.append(f'{srv} {fmt(s["itemmania"]["price"])}원')
    desc = (
        f'{data.get("updatedLabel", "")} 기준 {copy.get("name_label", g["name"])} {g["money"]} 시세 — '
        + (" · ".join(fact_parts) + ". " if fact_parts else "")
        + f'{f["cheapUnit"]}당 단가를 서버 {f["nSrv"]}곳으로 정리하고, 아이디팜 최저가와 아이템매니아 전일 시세를 나란히 비교해 '
          f'더 싼 쪽 배지·차액·최소 구매 금액까지 보여 줍니다. 19세 미만 이용 불가.'
    )

    keywords = [
        f'{g["name"]} {g["money"]} 시세',
        f'{g["name"]} 서버별 시세',
        f'{g["name"]} {g["money"]} 가격',
        f'{g["name"]} 아이디팜',
        f'{g["name"]} 아이템매니아',
        f'{g["name"]} 게임머니',
        f'{g["money"]} 시세',
        "게임머니 시세 비교",
        "아이디팜 파트너스",
    ] + [f'{g["name"]} {srv} {g["money"]} 시세' for srv in copy["title_srv"]]

    tokens["title"] = title
    tokens["desc"] = desc
    tokens["keywords"] = ", ".join(dict.fromkeys(keywords))

    intro = tpl(copy["intro"], tokens)
    insight = tpl(copy["insight"], tokens)
    read = tpl(copy["read"], tokens)

    # ── FAQ (일부는 실제 수치로 계산) ──
    faq = []
    faq.append((
        f'{g["name"]} {g["money"]} 시세는 어디서 확인하나요?',
        f'이 페이지 표에 {g["name"]} {f["nSrv"]}개 서버의 {g["money"]} 단가를 {data.get("updatedLabel", "")} 기준으로 정리했습니다. '
        f'아이디팜은 ‘최저가 물품’ 단가, 아이템매니아는 전일({quote_date}) 일자별 시세입니다. '
        f'원본은 game-deal/prices.json 하나이고, 값이 바뀌면 이 페이지가 그 파일을 다시 읽어 같은 표를 최신 값으로 갱신합니다.',
    ))
    faq.append((
        f'{g["name"]} {g["money"]}가 가장 싼 서버는 어디인가요?',
        f'표 기준으로 가장 낮은 쪽은 {f["cheapSrv"]} {f["cheapPrice"]}원({f["cheapUnit"]}당), '
        f'가장 높은 쪽은 {f["priceySrv"]} {f["priceyPrice"]}원{f["priceyTie"]}입니다. 두 값의 차이는 {f["gap"]}원입니다. '
        f'단가가 낮아도 최소 구매 금액이 크면 실제 결제액이 달라지니 함께 보세요.',
    ))
    if f["bothMin"]:
        faq.append((
            "아이디팜과 아이템매니아 중 어디가 더 싼가요?",
            f'같은 기준(최저가 대 최저가)으로 비교되는 {f["bothMin"]}개 서버에서 아이디팜이 더 싼 곳은 {f["idfWin"]}곳, '
            f'아이템매니아가 더 싼 곳은 {f["imWin"]}곳, 차이가 없는 곳은 {f["same"]}곳입니다. '
            + (f'아이템매니아 값이 평균 시세인 {f["bothAvg"]}개 서버는 ‘평균가 대비’로만 표시해 우열을 단정하지 않았습니다. ' if f["bothAvg"] else "")
            + '실제 결제 금액은 수량·판매자 등급에 따라 달라집니다.',
        ))
    else:
        faq.append((
            "아이디팜과 아이템매니아 중 어디가 더 싼가요?",
            f'{g["name"]} 시세는 아이디팜 최저가와 아이템매니아 '
            + ('평균가' if f["bothAvg"] else '전일 시세')
            + '를 같은 기준으로 나란히 비교한 서버가 없습니다. 표에서 ‘평균가 대비’ 표시를 확인하고, '
              '실제 결제 금액은 각 사이트 링크에서 직접 비교하세요.',
        ))
    faq.append((
        f'{g["name"]} {g["money"]}를 살 때 최소 구매 금액은 얼마인가요?',
        f'아이디팜 표 기준으로 가장 적게 살 수 있는 금액은 {f["minOrder"]}원({f["minOrderSrv"]})입니다. '
        f'서버마다 최소 구매 금액이 달라서, 필요한 양이 적다면 최소 구매가 낮은 서버부터 보는 편이 낫습니다.',
    ))
    faq.append((
        f'19세 미만도 {g["name"]} {g["money"]}를 거래할 수 있나요?',
        data.get("ageNotice", "게임 계정·게임머니 거래는 청소년유해매체물로 19세 미만은 이용할 수 없습니다."),
    ))
    faq.append((copy["faq_extra"][0], copy["faq_extra"][1]))

    # ── JSON-LD ──
    dataset_url = f"{page_url}#dataset"
    variables = [
        f'{g["name"]} {g["money"]} 아이디팜 최저가(원/{f["cheapUnit"]})',
        f'{g["name"]} {g["money"]} 아이템매니아 전일 시세(원/{f["cheapUnit"]})',
    ]
    meta = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage",
                "@id": f"{page_url}#webpage",
                "url": page_url,
                "name": title,
                "headline": copy["h1"],
                "description": desc,
                "inLanguage": "ko",
                "datePublished": date_pub,
                "dateModified": date_mod,
                "isPartOf": {"@type": "WebSite", "@id": f"{SITE}/#website", "name": BRAND, "url": f"{SITE}/"},
                "publisher": {"@type": "Organization", "name": BRAND, "url": f"{SITE}/about.html"},
                "about": [
                    {"@type": "Thing", "name": f'{g["name"]} {g["money"]} 시세'},
                    {"@type": "Thing", "name": "아이디팜·아이템매니아 사이트별 가격 비교"},
                ],
                "mainEntity": {"@id": dataset_url},
                "hasPart": {"@id": f"{page_url}#faq"},
                "significantLink": [f"{SITE}/game-info/prices.html", f"{SITE}/game-info/fee-compare.html"],
            },
            {
                "@type": "Dataset",
                "@id": dataset_url,
                "name": f'{g["name"]} 서버별 {g["money"]} 시세 (아이디팜·아이템매니아)',
                "description": (
                    f'{g["name"]} {f["nSrv"]}개 서버의 {g["money"]} 단가를 {f["cheapUnit"]}당으로 맞춰 '
                    f'아이디팜 최저가 물품 단가와 아이템매니아 전일 시세(평균·최저가)를 함께 담았습니다. '
                    f'기준 시각 {data.get("updatedLabel", "")}, 확인된 서버만 수록(추정값 없음).'
                ),
                "url": page_url,
                "isBasedOn": f"{SITE}/game-deal/prices.json",
                "creator": {"@type": "Organization", "name": BRAND, "url": f"{SITE}/about.html"},
                "datePublished": date_pub,
                "dateModified": date_mod,
                "temporalCoverage": f'{quote_date}/{date_mod}',
                "spatialCoverage": "KR",
                "inLanguage": "ko",
                "variableMeasured": variables,
                "measurementTechnique": "비로그인으로 공개된 아이디팜 ‘최저가 물품’ 단가와 아이템매니아 일자별 시세를 같은 단가 기준으로 환산해 병기",
                "distribution": {
                    "@type": "DataDownload",
                    "contentUrl": f"{SITE}/game-deal/prices.json",
                    "encodingFormat": "application/json",
                },
                "keywords": [f'{g["name"]} {g["money"]}', "게임머니 시세", "서버별 시세", "아이디팜", "아이템매니아"],
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": BRAND, "item": f"{SITE}/"},
                    {"@type": "ListItem", "position": 2, "name": "게임 정보", "item": f"{SITE}/game-info/"},
                    {"@type": "ListItem", "position": 3, "name": "통합 시세표", "item": f"{SITE}/game-info/prices.html"},
                    {"@type": "ListItem", "position": 4, "name": f'{g["name"]} {g["money"]} 시세', "item": page_url},
                ],
            },
            {
                "@type": "FAQPage",
                "@id": f"{page_url}#faq",
                "url": page_url,
                "inLanguage": "ko",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in faq
                ],
            },
        ],
    }

    idf = g.get("idfarm") or {}
    im = g.get("itemmania") or {}
    partner_btn = (
        f'<a class="btn-idfarm" href="{e(idf.get("partnerUrl"))}" target="_blank" rel="sponsored noopener">아이디팜에서 {e(g["name"])} {e(g["money"])} 시세 보기 →</a>'
        if idf.get("partnerUrl") else
        f'<a class="btn-idfarm" href="{e(idf.get("listUrl"))}" target="_blank" rel="noopener">아이디팜에서 {e(g["name"])} 보기 →</a>'
    )
    im_btn = (
        f'<a class="btn-itemmania" href="{e(im.get("url"))}" target="_blank" rel="noopener">아이템매니아에서 {e(g["name"])} 시세 보기 →</a>'
        if im.get("url") else ""
    )
    detail_btn = (
        f'<a class="btn-ghost" href="{e(g["detailUrl"])}">{e(g.get("detailLabel") or "상세 시세")} →</a>'
        if g.get("detailUrl") else ""
    )

    meta_line = (
        f'서버별 단가 비교 · 아이디팜 확인 {e(idf.get("checkedAt", ""))}'
        + (f' / 아이템매니아 {e(im.get("quoteDate", ""))} 시세({e(im.get("checkedAt", ""))} 확인)' if im else ' / 아이템매니아 시세 없음')
    )
    checked_line = (
        f'출처: <a href="{e(idf.get("listUrl"))}" target="_blank" rel="noopener">아이디팜 {e(g["name"])} 게임머니 페이지</a>'
        + (' · 파트너스 링크 연결' if idf.get("partnerUrl") else ' · 일반 링크')
        + (f' / <a href="{e(im.get("url"))}" target="_blank" rel="noopener">아이템매니아 {e(g["name"])} 시세</a> · 제휴 링크 아님' if im else '')
    )

    gear_html = "\n".join(
        f'''        <a class="gear-card" href="{u}" target="_blank" rel="noopener noreferrer sponsored">
          <span class="kind">{e(k)}</span>
          <span class="nm">{e(nm)}</span>
          <span class="pr">{e(pr)}{f'<em>{e(old)}</em>' if old else ''}</span>
          <span class="go">쿠팡에서 보기 →</span>
        </a>''' for k, nm, pr, old, u in GEAR
    )

    others_html = "\n".join(
        f'''        <a class="other" href="price-{e(x["id"])}.html">
          <span class="nm">{e(x["name"])}</span>
          <span class="mn">{e(x["money"])} · 서버 {len(x.get("servers") or [])}곳</span>
        </a>''' for x in sorted(others, key=lambda y: [z["id"] for z in games].index(y["id"]))
    )

    faq_html = "\n".join(
        f'''        <div class="faq-item">
          <h3>{e(q)}</h3>
          <p>{e(a)}</p>
        </div>''' for q, a in faq
    )

    desc_disclosure = data.get("disclosure", "")
    age_notice = data.get("ageNotice", "")

    body = f"""
<main id="main">
  <section class="hero wrap">
    <span class="eyebrow">🎮 {e(g["name"])} · {e(g["money"])} · 서버 {f["nSrv"]}곳</span>
    <h1>{e(copy["h1"])}</h1>
    <p class="lead">{e(intro)}</p>
    <div class="ph-wrap">
      <span class="stamp"><span class="dot" aria-hidden="true"></span><span id="stampText">{e(data.get("updatedLabel", ""))} 기준 · 마지막 갱신</span></span>
      <span class="stamp muted">출처: 아이디팜 매물 최저가 · 아이템매니아 전일 시세</span>
      <span class="stamp age">19세 이상 이용</span>
    </div>
    <nav class="crumbs" aria-label="위치">
      <a href="../">홈</a><span class="sep" aria-hidden="true">›</span>
      <a href="./">게임 정보</a><span class="sep" aria-hidden="true">›</span>
      <a href="prices.html">통합 시세표</a><span class="sep" aria-hidden="true">›</span>
      <span aria-current="page">{e(g["name"])} {e(g["money"])} 시세</span>
    </nav>
  </section>

  <div class="wrap" id="priceApp" data-state="static" data-game="{e(gid)}">
    <div class="highlights" id="highlights">
        {highlights_html(g)}
    </div>

    <div class="tools">
      <div class="search">
        <svg class="ico" viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="6.8" cy="6.8" r="4.6" stroke="currentColor" stroke-width="1.7"/><path d="M10.4 10.4L14 14" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>
        <label for="q" style="position:absolute;left:-9999px">서버 검색</label>
        <input id="q" type="search" placeholder="서버 이름 검색 — {e(copy["title_srv"][0])}, {e(copy["title_srv"][1])}" autocomplete="off">
      </div>
      <span class="count" id="srvCount">{f["nSrv"]}개 서버</span>
    </div>

    <section class="panel" aria-labelledby="tblTitle">
      <div class="panel-head"><h2 id="tblTitle">{e(g["name"])} 서버별 {e(g["money"])} 시세</h2><span class="badge">{e(g["money"])}</span></div>
      <p class="meta" id="metaLine">{meta_line}</p>
      <div class="table-wrap">
        <table class="p-table" id="priceTable">
          <caption style="position:absolute;left:-9999px">{e(g["name"])} 서버별 아이디팜·아이템매니아 {e(g["money"])} 단가 비교</caption>
          <thead>
            <tr>
              <th scope="col">서버</th>
              <th scope="col" class="num">아이디팜<span class="src">최저가 물품</span></th>
              <th scope="col" class="num">아이템매니아<span class="src">{'전일 최저가·평균' if im.get('hasMin') else ('전일 평균 시세' if im else '시세 없음')}</span></th>
              <th scope="col">비교</th>
            </tr>
          </thead>
          <tbody id="priceTableBody">
{table_rows_html(g)}
          </tbody>
        </table>
      </div>
      <div class="p-rows" id="priceRows">
{card_rows_html(g)}
      </div>
      <p class="none" id="emptyRow" hidden>검색어와 맞는 서버가 없습니다. 검색어를 지우면 전체 서버를 다시 볼 수 있습니다.</p>
      <p class="checked" id="checkedLine">{checked_line}</p>
    </section>

    <div class="actions">
      {partner_btn}
      {im_btn}
      {detail_btn}
      <a class="btn-ghost" href="prices.html">10개 게임 통합 시세표 →</a>
      <a class="btn-ghost" href="fee-compare.html">4사 수수료 비교 →</a>
    </div>

    <section class="prose" aria-labelledby="readTitle">
      <h2 id="readTitle">{e(g["name"])} {e(g["money"])} 시세, 이렇게 읽으면 됩니다</h2>
      <p>{e(read)}</p>
      <ul>
        <li><b>아이디팜</b> — 게임머니 매물의 <b>‘최저가 물품’ 단가</b>입니다. 가장 싼 매물 하나의 값이라 최소 구매 금액이 함께 붙습니다.</li>
        <li><b>아이템매니아</b> — <b>전일 일자별 시세</b>입니다. 최저가를 공개하는 게임은 최저가로, 평균만 공개하는 게임은 평균으로 비교합니다.</li>
        <li><b>배지</b> — 두 값이 모두 최저가일 때만 ‘아이디팜 최저 / 아이템매니아 최저 / 동일’을 붙이고, 평균과 비교한 행은 ‘평균가 대비’라고 적었습니다.</li>
        <li><b>단가 기준</b> — 사이트끼리 기준이 다르면 같은 단위로 환산해 비교하고, 환산 전 금액을 작은 글씨로 남겼습니다.</li>
      </ul>
      <h2>{e(g["name"])} {e(g["money"])} 시세 요약</h2>
      <p>{e(insight)}</p>
      <h3>데이터 기준 메모</h3>
      {note_html(g.get("note"))}
      <p class="sponsor-note"><b>광고·제휴 안내:</b> {e(desc_disclosure)} {e(age_notice)}</p>
    </section>

    <section aria-labelledby="faqTitle">
      <h2 id="faqTitle" style="font-size:21px;letter-spacing:-.035em;margin:34px 0 12px;font-weight:820">{e(g["name"])} {e(g["money"])} 시세 자주 묻는 질문</h2>
      <div class="prose">
{faq_html}
      </div>
    </section>

    <section aria-labelledby="gearTitle">
      <h2 id="gearTitle" style="font-size:21px;letter-spacing:-.035em;margin:34px 0 12px;font-weight:820">게이밍 기어, 지금 많이 사는 4종</h2>
      <div class="gear">
{gear_html}
      </div>
      <p class="ad-note"><b>이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</b> 상품 가격·재고·배송 조건은 쿠팡 결제 직전에 확인하세요. 구매·배송·환불은 쿠팡에서 이루어집니다.</p>
    </section>

    <section aria-labelledby="othersTitle">
      <h2 id="othersTitle" style="font-size:21px;letter-spacing:-.035em;margin:34px 0 12px;font-weight:820">다른 게임 서버별 시세</h2>
      <div class="others">
{others_html}
      </div>
      <p class="sponsor-note">10개 게임을 한 화면에서 비교하려면 <a href="prices.html">통합 시세표</a>로, 수수료·보상 조건은 <a href="fee-compare.html">4사 수수료 비교</a>로 이어집니다.</p>
    </section>
  </div>

  <noscript>
    <div class="wrap">
      <div class="callout note" style="margin-top:20px">
        <span class="callout-title">JavaScript가 꺼져 있습니다</span>
        <p>위 시세 표는 서버에서 미리 그린 값이라 JavaScript 없이도 읽을 수 있습니다. 화면의 기준 시각·값은 <a href="../game-deal/prices.json">prices.json</a>을 마지막으로 갱신한 시점의 값이며, 실시간 값은 <a href="{e(idf.get("listUrl", "https://idfarm.co.kr/ItemMarket/gameMoney?trx_type=SELL"))}" target="_blank" rel="noopener">아이디팜 게임머니</a>와 <a href="https://www.itemmania.com/game_info/money/" target="_blank" rel="noopener">아이템매니아 시세</a>에서 확인하세요.</p>
      </div>
    </div>
  </noscript>
</main>
"""

    html_doc = head_block(g, copy, tokens, page_url, meta) + body + FOOTER + "\n<script>" + JS + "</script>\n</body>\n</html>\n"
    return html_doc, tokens


# ── sitemap / llms / hub 파일 갱신 ───────────────────────────────────────
def upsert_sitemap(entries, date_str):
    xml = SITEMAP.read_text(encoding="utf-8")
    changed = 0
    for loc, freq, prio in entries:
        block_re = re.compile(r"<url>\s*<loc>" + re.escape(loc) + r"</loc>.*?</url>", re.S)
        m = block_re.search(xml)
        if m:
            block = m.group(0)
            new_block = re.sub(r"<lastmod>[^<]*</lastmod>", f"<lastmod>{date_str}</lastmod>", block, count=1)
            if new_block != block:
                xml = xml[:m.start()] + new_block + xml[m.end():]
                changed += 1
        else:
            new_block = (
                "  <url>\n"
                f"    <loc>{loc}</loc>\n"
                f"    <lastmod>{date_str}</lastmod>\n"
                f"    <changefreq>{freq}</changefreq>\n"
                f"    <priority>{prio}</priority>\n"
                "  </url>\n"
            )
            xml = xml.replace("</urlset>", new_block + "</urlset>")
            changed += 1
    SITEMAP.write_text(xml, encoding="utf-8")
    return changed


def update_llms(games, data):
    txt = LLMS.read_text(encoding="utf-8")
    lines = [
        "## 게임별 서버별 시세 페이지 (10개, 매일 10:00 갱신)",
        "",
        f"게임 하나를 검색해 들어온 사람과 AI가 바로 서버별 표를 읽을 수 있도록 게임마다 전용 시세 페이지를 두었습니다. "
        f"모든 페이지가 같은 원본(`/game-deal/prices.json`, 기준 {data.get('updatedLabel', '')})을 쓰고, "
        "페이지 안에 시세 표가 정적으로 들어 있어 JavaScript 없이도 값이 읽힙니다.",
        "",
    ]
    for g in games:
        f = facts(g)
        lines.append(
            f"- [{g['name']} {g['money']} 시세 — {'·'.join(GAME_COPY[g['id']]['title_srv'])}]"
            f"({SITE}/game-info/price-{g['id']}.html): 서버 {f['nSrv']}곳의 {f['cheapUnit']}당 단가. "
            f"아이디팜 최저가와 아이템매니아 전일 시세를 나란히 비교하고, 최저 {f['cheapSrv']} {f['cheapPrice']}원. "
            f"최소 구매 금액·확인 시각·출처 링크 포함."
        )
    block = "\n".join(lines) + "\n"

    head_re = re.compile(r"^## 게임별 서버별 시세 페이지.*?(?=^## )", re.S | re.M)
    if head_re.search(txt):
        txt = head_re.sub(block + "\n", txt, count=1)
    else:
        # '## 게임 정보 (…' 섹션 앞에 끼워 넣는다.
        marker = "## 게임 정보 ("
        idx = txt.find(marker)
        if idx < 0:
            txt = txt.rstrip() + "\n\n" + block
        else:
            txt = txt[:idx] + block + "\n" + txt[idx:]
    LLMS.write_text(txt, encoding="utf-8")


def update_hub_cards(games):
    if not HUB.exists():
        return False
    doc = HUB.read_text(encoding="utf-8")
    start, end = "<!-- price-pages:start -->", "<!-- price-pages:end -->"
    if start not in doc or end not in doc:
        return False
    cards = []
    for g in games:
        f = facts(g)
        cards.append(
            f'        <a class="pcard" href="price-{g["id"]}.html">\n'
            f'          <span class="pname">{e(g["name"])}</span>\n'
            f'          <span class="psrv">{e(" · ".join(GAME_COPY[g["id"]]["title_srv"]))}</span>\n'
            f'          <span class="pval">{e(f["cheapUnit"])}당 <b>{f["cheapPrice"]}원</b>부터</span>\n'
            f'        </a>'
        )
    new = start + "\n" + "\n".join(cards) + "\n      " + end
    doc = re.sub(re.escape(start) + r".*?" + re.escape(end), new, doc, count=1, flags=re.S)
    HUB.write_text(doc, encoding="utf-8")
    return True


def bump_date_modified(files, date_str):
    n = 0
    for p in files:
        if not p.exists():
            continue
        s = p.read_text(encoding="utf-8")
        s2, k = re.subn(r'"dateModified": "\d{4}-\d{2}-\d{2}"', f'"dateModified": "{date_str}"', s)
        if k:
            p.write_text(s2, encoding="utf-8")
            n += k
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="lastmod/dateModified로 쓸 날짜 (YYYY-MM-DD). 기본은 prices.json updatedAt 날짜")
    ap.add_argument("--published", help="새로 만드는 페이지에 넣을 datePublished (기존 파일에 값이 있으면 그 값을 유지)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    data = json.loads(PRICES_JSON.read_text(encoding="utf-8"))
    games = data["games"]

    upd = data.get("updatedAt") or ""
    m = re.match(r"(\d{4}-\d{2}-\d{2})", upd)
    date_mod = args.date or (m.group(1) if m else TODAY.isoformat())

    if args.dry_run:
        for g in games:
            f = facts(g)
            print(f'{g["id"]:18s} servers={f["nSrv"]:2d} cheap={f["cheapSrv"]}({f["cheapPrice"]}) '
                  f'pricey={f["priceySrv"]}({f["priceyPrice"]}) minOrder={f["minOrder"]}')
        print("date:", date_mod)
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written = []
    for g in games:
        out = OUT_DIR / f'price-{g["id"]}.html'
        date_pub = args.published or date_mod
        if out.exists() and not args.published:
            mm = re.search(r'"datePublished": "(\d{4}-\d{2}-\d{2})"', out.read_text(encoding="utf-8"))
            if mm:
                date_pub = mm.group(1)
        doc, tokens = build_page(g, data, games, date_pub, date_mod)
        out.write_text(doc, encoding="utf-8")
        written.append((out.name, len(doc.encode("utf-8")), tokens["title"]))

    entries = [(f"{SITE}/game-info/price-{g['id']}.html", "daily", "0.8") for g in games]
    entries += [(f"{SITE}/game-info/prices.html", "daily", "0.9"), (f"{SITE}/game-info/", "daily", "0.9")]
    n_sitemap = upsert_sitemap(entries, date_mod)
    update_llms(games, data)
    hub_ok = update_hub_cards(games)
    n_dm = bump_date_modified([PRICES_HTML, HUB], date_mod)

    print(f"빌드 완료 · 기준 {data.get('updatedLabel', '')} · lastmod {date_mod}")
    for name, size, title in written:
        print(f"  {name:34s} {size:>7,}B  {title}")
    print(f"  sitemap: {n_sitemap}개 URL 갱신 / llms.txt 블록 갱신 / hub 카드: {'갱신' if hub_ok else '건너뜀'} / dateModified {n_dm}곳")
    return 0


if __name__ == "__main__":
    sys.exit(main())
