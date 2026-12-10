# 한국어 처리와 구독 규정이 성패를 가르는 AI 자료 보관함

> 조사 기준일: 2026-11-30. 이 보고서는 `research_notes/AI 자료 정리 검색 서비스 조사/`의 노트 7개를 종합했다.
> 검증: 작성 후 별도 검증에서 핵심 주장 16건을 원문과 대조했다. 14건 확인(일부는 단서 포함), 1건 부분 확인(Docker IP 문제), 1건 확인 불가(AWS 블로그 수치). 지적된 곳은 고쳤다.
> 표기: **[필수]** = 교수님이 정한 기본 기능, **[추가]** = 학생 본인이 더한 기능. **(추정)** = 출처로 확인된 사실이 아니라 노트 작성자나 이 보고서의 판단. **(검색 요약 기준)**, **(2차 자료)** = 원문을 직접 읽지 못하고 검색 결과 요약이나 언론·블로그로만 확인한 내용.

## 핵심 결론

**첫째**, "넣기만 하면 AI가 정리하고 문장으로 찾아 준다"는 서비스는 상용(mymind, Recall, Fabric 등)과 오픈소스(Karakeep, paperless-ai, Khoj 등) 모두 이미 많지만, **한국어 문서(HWP·카카오톡)를 처리하면서 내 PC에서 돌아가는 서비스는 이번 조사에서 확인되지 않았고**, 이 서비스가 차별점을 가질 수 있는 곳은 여기다. **둘째**, 가장 큰 위험은 기술이 아니라 **Claude 구독 사용 규정**이다. 나 혼자 쓰면서 공식 Claude Code(`claude -p`)를 부르는 방식은 공식 문서와 가장 잘 맞지만, 팀원 요청을 내 구독으로 처리하거나 CLIProxyAPI 같은 중계 도구를 쓰는 방식은 약관의 금지 문구에 해당할 가능성이 높다(Anthropic의 공식 해석이 아니라 이 보고서의 판단). **셋째**, 그래서 "PostgreSQL 하나 + 컨테이너 5~6개 + 키워드·의미 검색 결합 + AI는 제안하고 사람이 고치는 구조"로 [필수] 기능을 먼저 끝내고, 팀 공유·논문 추천 같은 [추가] 기능은 AI 호출 경로를 따로 떼어 나중에 붙이는 것이 가장 안전하고 효과적이다.

## 세 결론은 각각 이런 근거에서 나왔다

| 결론 | 핵심 근거 | 근거의 성격 |
|---|---|---|
| 1. 시장은 차 있지만 한국어·자체 호스팅 칸은 비어 있다 | 조사한 상용 18개 제품 중 로컬 사용이 확인된 것은 Obsidian뿐(나머지는 클라우드 전용으로 보이나 공식 확인은 못 함), 카카오톡 캡처를 지원하는 제품은 못 찾음, 한국 서비스는 연구·요약·음성 쪽에 몰림 ([Liner](https://liner.com/ko), [Readray](https://readray.ai/)). 오픈소스 OCR 기본값이 영어이고 한국어는 따로 설정해야 함 ([Karakeep Docs](https://docs.karakeep.com/configuration/environment-variables)) | "없다"를 증명한 것은 아님. 못 찾았다는 사실 + 추정 |
| 2. 가장 큰 위험은 구독 규정 | Anthropic 법무 문서가 외부 개발자(third-party developers)가 "사용자를 대신해 구독 자격으로 요청을 보내는 것"과 "자격증명·토큰을 모으거나 저장하거나 중계하는 것"을 금지 ([Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)). CLIProxyAPI 사용자의 계정 비활성화 보고 ([Issue #2211](https://github.com/router-for-me/CLIProxyAPI/issues/2211)) | 문구는 공식 확인. 개인 사용의 경계와 정지 원인은 미확정 |
| 3. 단순한 구조로 필수부터 | 성공한 오픈소스의 공통 구조(원본 보존, 비동기 작업, 키워드+의미 검색, AI 제안 후 검토), RAGFlow는 최소 16GB RAM 권장 ([RAGFlow](https://github.com/infiniflow/ragflow)), 한국어 검색은 PostgreSQL 기본 기능으로 안 됨 ([AWS 블로그](https://aws.amazon.com/ko/blogs/tech/aurora-postgresql-pg-bigm-pgvector-korean-hybrid-search/)) | 부품은 출처 있음. 전체 조합은 추정 |

아래 각 절은 이 세 결론을 자세히 뒷받침하고, 결론마다 무엇을 실제로 해야 하는지로 이어진다.

교수님이 정한 [필수] 기능이 이 보고서의 어디에서 다뤄지는지는 다음과 같다.

| 교수님 [필수] 기능 | 다룬 곳 |
|---|---|
| 내 컴퓨터에서 도커 컨테이너로 동작 | 3절 전체 그림 |
| 운영 중 AI는 Claude 구독 | 3절 런타임 AI |
| 아무 문서나 드랍 → 검색하기 좋게 변환 저장 (DB 자유) | 3절 문서 변환, 데이터베이스와 임베딩 |
| AI가 자동으로 분류·관리·저장 | 3절 자동 다단계 분류 |
| 문장으로 검색 → 원문과 함께 결과 | 3절 한국어 검색 |
| 읽기·수정·편집 | 5절 Notion 표 6번, 4절 (f) |
| 전체 데이터 구조를 3D 또는 2D로 한눈에 | 3절 전체 구조 화면 |

---

## 1. 이미 있는 서비스: 상용은 "정리 0번", 오픈소스는 "원본 보존"을 판다

### 상용 서비스 비교

상용 시장의 핵심 제품은 2026년 11월 현재 대부분 운영 중이다. 가장 큰 사건은 **Mem이 2026-11-16에 서비스 종료를 발표한 것**으로, 2026-12-18부터 읽기 전용, 2027-01-15에 접속 불가가 된다 ([Mem 공지](https://get.mem.ai/blog/mem-is-shutting-down)). 가격은 월 몇 달러~20달러대 구독에 "AI 사용량 한도"로 요금제를 나누는 방식이 표준이다.

| 제품 | 상태 | 핵심 약속 | 가격(공식 확인분) | 이 과제와 관련된 점 |
|---|---|---|---|---|
| mymind | 운영 | 폴더·태그 없이 저장, AI가 자동 분류 | $7.99/월, $12.99/월 ([mymind](https://mymind.com/pricing)) | "정리 안 함" 약속이 [필수]와 가장 비슷. 자동 태그가 믿을 만하지 않다는 리뷰 있음 |
| Fabric | 운영 | 파일·노트·북마크를 한곳에, 수동 태깅 불필요 | Plus $8/월, Pro $18/월, Max $54/월(연 결제), 무료 없음 ([Fabric](https://fabric.so/pricing-and-plans)) | 이메일 전달 캡처, AI 에이전트·230개 이상 연동을 내세움 |
| Recall | 운영 | 저장→요약→연결(지식 그래프)→퀴즈 | Free(월 요약 10회), Plus $10/월, Max $38/월 ([Recall](https://www.recall.it/pricing)) | 지식 그래프·Markdown 내보내기 |
| Mem | **종료 예정** | AI 중심 노트 | 청구 중단 | 내보내기·소유권의 중요성을 보여 준 사례 |
| NotebookLM | 운영 | 내가 넣은 자료에만 근거해 답변 | 무료(노트북당 자료 50개) + 유료로 한도 상향 ([도움말](https://support.google.com/notebooklm/answer/16213268?hl=en)) | "답에 원문 인용"의 대표 사례. 한국에서는 워터마크 자동 적용 |
| Notion AI | 운영 | 직접 짜는 작업공간 + AI | Plus 14,000원/좌석/월, Business 30,000원 ([Notion](https://www.notion.com/pricing)) | 정리를 사람이 함. AI는 Business에 포함, 무료·Plus는 체험 한도 |
| Readwise Reader | 운영 | 읽고 밑줄, AI 요약·질문 | $9.99/월(연 결제) ([Readwise](https://readwise.io/pricing)) | MCP·CLI·API 제공 |
| Obsidian | 운영 | 내 PC의 Markdown 파일 | 개인 무료, Sync $4/월 ([Obsidian](https://obsidian.md/pricing)) | **조사한 상용 제품 중 로컬 사용이 확인된 유일한 제품**(나머지는 공식 확인 못 함). AI는 플러그인, 설정 부담 |
| Evernote | 운영 | 클리핑 + AI 비서·의미 검색 | Starter $14.99/월, Advanced $24.99/월 ([Recall 비교글, 경쟁사 자료](https://www.recall.it/compare/best-second-brain-apps)) | 가격 인상 불만 사례 있음(개별 사례, 검증 안 됨) |
| Copilot Notebooks | 운영 | 고른 자료에 근거한 답변 | 개인 가격 미확인 | 노트북당 최대 300개 자료. 자료를 다 참조하지 않는 테스트 결과 ([Office-Watch](https://office-watch.com/2026/copilot-notebooks-explained/)) |
| 라이너(한국) | 운영 | AI 검색·논문 검색 | 가격 미표기 | 개인 보관함이 아니라 연구·문서 쪽 |
| Readray(구 Lilys, 한국 기원) | 운영 | 논문·영상 요약, 문장을 원문 구절로 연결 | 가격 미표기 ([Readray](https://readray.ai/)) | 이 과제의 "원문과 함께 보여 주기"와 가장 가까운 한국 기원 서비스 |
| 클로바노트(네이버) | 운영 | 음성 기록 요약 | 무료 월 300분 (검색 요약 기준) | 음성 중심, 자료 보관함 아님 |

Heptabase, Capacities, Tana, Raindrop의 가격은 공식 페이지로 확인하지 못해 표에서 뺐다.

### 오픈소스·자체 호스팅 프로젝트 비교

별 수는 2026-11-30 조회 시점 GitHub 페이지 표기다. 최신 릴리스 날짜는 대부분 확인하지 못했다.

| 프로젝트 | 별 | 라이선스 | 무엇인가 / 구조 | Claude 지원 | 이 과제에 주는 교훈 |
|---|---|---|---|---|---|
| Karakeep (구 Hoarder) | 31.0k | AGPL-3.0 | 북마크·노트·PDF 보관. Next.js + Meilisearch + 헤드리스 Chrome, 기능별 작업자(워커) 분리 ([GitHub](https://github.com/karakeep-app/karakeep)) | 문서상 OpenAI·Ollama만 | 1인 개발 규모에 가장 가까운 구조. 자동 요약은 기본 꺼짐 |
| Paperless-ngx | 48.8k | GPL-3.0 | 스캔 문서 보관. 감사 로그, 30일 휴지통, 파일 버전, 공유 링크 ([Docs](https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/dev/docs/usage.md)) | 본체는 LLM 아닌 기계학습 분류기 | **변경 기록·복구 설계의 가장 좋은 참고 모델** |
| paperless-ai | 6.2k | MIT | Paperless-ngx용 AI 애드온, 키워드+벡터 검색으로 출처 붙은 답변 ([GitHub](https://github.com/clusterzx/paperless-ai)) | API 키로 지원 | 스스로 "취미 프로젝트, 코드 대부분 AI 작성"이라고 밝힘 |
| Khoj | 38.3k | AGPL-3.0 | AI 비서 + 내 문서 검색, PDF·Word·Notion 입력 ([GitHub](https://github.com/khoj-ai/khoj)) | 모델 예시에 Claude | 2026년 활동 여부 불명 |
| AnythingLLM | 약 68.8k | MIT | 문서 넣고 질문하는 RAG(검색해서 답하기) 플랫폼, 기본 벡터DB LanceDB ([GitHub](https://github.com/Mintplex-Labs/anything-llm)) | API 키로 지원 | 다중 사용자는 Docker 버전만 |
| Onyx (구 Danswer) | 33.6k | MIT(커뮤니티판) | 팀용 검색·RAG, 컨테이너 여러 개 ([GitHub](https://github.com/onyx-dot-app/onyx)) | API 키로 지원 | 권한·질의 기록은 유료판 기능 |
| RAGFlow | 약 94.9k | Apache-2.0 | 문서 레이아웃 인식 + 인용 답변, 지식 그래프·마인드맵 ([GitHub](https://github.com/infiniflow/ragflow)) | – | 최소 4 CPU·16GB RAM 권장. 1인 과제엔 무거움 |
| SurfSense | 17.3k | Apache-2.0 | "NotebookLM 오픈소스 대안", 원본은 안 바꾸고 변환은 새 파일로 ([GitHub](https://github.com/MODSetter/SurfSense)) | OpenAI 호환 API | OCR 언어에 한국어 언급 없음 |
| Memos | 64.8k | MIT | 메모 앱, 컨테이너 1개 + SQLite ([GitHub](https://github.com/usememos/memos)) | AI 없음 | 가장 단순한 운영 형태의 예 |
| Reor | 약 8.5k | AGPL-3.0 | 로컬 AI 노트, 유사 노트 자동 연결 ([GitHub](https://github.com/reorproject/reor)) | – | **2026-03-07 보관(유지보수 중단)** |
| llmwiki | 약 1.8k | Apache-2.0 | Karpathy "LLM Wiki" 구현. Claude가 MCP로 붙어 Markdown 위키를 직접 편집 ([GitHub](https://github.com/lucasastorian/llmwiki)) | Claude가 직접 조작 | 검색 인덱스는 파생물, 원본이 기준 |

Claude를 지원하는 오픈소스는 llmwiki(Claude가 MCP로 직접 붙는 방식)를 빼면 모두 **API 키 방식**으로만 확인됐고, Claude 구독이나 Claude Code를 백엔드로 쓰는 프로젝트는 찾지 못했다. 이 과제의 "[필수] 운영 중 AI는 구독 Claude" 조건을 그대로 따르는 선례가 없다는 뜻이다.

## 2. 이런 서비스는 "무엇을 안 해도 되게 해 주는가"로 기획한다

상용 제품의 기획은 한 줄 약속에서 시작한다. mymind는 폴더를, Fabric은 수동 태깅을, Recall은 잊어버림을, NotebookLM은 AI의 지어내기를 "안 해도 되게" 해 준다고 약속한다 ([mymind](https://mymind.com/pricing), [Fabric](https://fabric.so), [Recall](https://www.recall.it)). 이 과제의 [필수] 요구도 같은 틀에 들어간다. "흩어진 자료를 손으로 정리하지 않아도 된다"가 약속이고, "결과와 원문을 함께 보여 준다"는 NotebookLM·Copilot Notebooks·Readray가 이미 표준으로 만든 화면 방식이다. 즉 기본 흐름만으로는 차별점이 약하고(추정), **어떤 자료를(한국어·HWP·카톡) 어디서(내 PC) 처리하느냐**가 차별점이 된다.

공통 기능 세트는 네 덩어리다. **모으기**는 브라우저 확장, 모바일, 파일 업로드가 표준이고, 이메일 전달은 Fabric 정도만 확인됐으며 메신저 봇을 지원하는 제품은 찾지 못했다. **자동 처리**는 자동 태그, 요약, 이미지 속 글자 읽기(OCR), 관련 자료 자동 묶음이다. **찾기**는 뜻으로 찾는 의미 검색과 출처가 붙은 답변이다. **2026년의 새 흐름**은 AI 에이전트와 MCP(외부 AI가 내 자료를 읽게 해 주는 연결 규격)로, Readwise·Recall·Readray가 MCP를 제공한다. 오픈소스 쪽에서는 기능보다 **구조**가 공통적이다. 원본 파일은 바꾸지 않고 뽑아낸 글자와 AI 정보(태그·요약)를 따로 저장하며, 무거운 일(크롤링·OCR·AI 호출)은 뒤에서 차례로 처리하고, AI 결과는 "제안"으로 두어 사람이 검토할 수 있게 한다 ([paperless-gpt](https://github.com/icereed/paperless-gpt), [Karakeep Docs](https://docs.karakeep.com/configuration/environment-variables)).

반복되는 약점은 다섯 가지이고, 각각 이 서비스의 설계 기준이 된다. 다만 근거 대부분이 2차 자료나 경쟁사 글이라는 점을 함께 적는다.

| 약점 | 근거 | 이 서비스에서의 대응 |
|---|---|---|
| 자동 태그가 들쭉날쭉하고 구조를 통제하기 어렵다 | mymind 리뷰 ([Saner 리뷰, 경쟁사 글](https://www.saner.ai/blogs/mymind-reviews)), 벤더 랭킹 글 ([ainotely](https://ainotely.com/blog/second-brain-app/)) | AI 분류를 쉽게 고치고, 고친 것은 AI가 다시 덮어쓰지 못하게 잠금 |
| 서비스가 망하면 AI가 만든 연결은 못 가져간다 | Mem 종료, "내보내기는 노트만, AI가 알던 것은 못 가져감" ([DEV Community, 벤더 글](https://dev.to/affineofficial/mem-is-shutting-down-your-ai-second-brain-exports-notes-not-what-the-ai-knew-17ln)) | 원본 + Markdown + 분류 정보를 열린 형식으로 내보내기 |
| 가격 인상·AI 요금 불만 | Evernote 리뷰 (검색 요약 기준, [TidBITS](https://talk.tidbits.com/t/evernote-2026-price-tiers-floored-me/33792)) | 자체 호스팅이라 해당 없음. 단 구독 한도 문제는 남음 |
| AI가 넣어 준 자료를 다 참조하지 않는다 | Copilot Notebooks 테스트 ([Office-Watch](https://office-watch.com/2026/copilot-notebooks-explained/)) | 검색은 코드가 하고, AI에는 찾은 원문 조각만 주며 화면에 출처를 항상 표시 |
| 모으기는 되는데 관리가 안 돼 방치된다 | 블로그 의견, 근거 약함 ([brain-tube](https://brain-tube.com/blog/what-second-brain-apps-get-wrong)) | 오래된 자료 다시 보여 주기 같은 보완 기능(5절) |

"AI 분류를 사용자가 쉽게 고치는 기능"을 판매 포인트로 내세운 제품은 이번 조사에서 확인되지 않았다(부재 증명은 아님). 또 오픈소스 어디에서도 감사 로그(누가 언제 무엇을 바꿨는지 남기는 기록)에 **IP 주소를 기록한다는 선례는 찾지 못했다**. [추가] 변경 기록 탭은 참고할 모델 없이 직접 설계해야 한다는 뜻이다.

## 3. 권장 구조: PostgreSQL 하나와 "구독 Claude는 나만, 사람이 최종 승인"

### 전체 그림

노트들이 제안하는 구성(추정)은 Docker Compose(여러 컨테이너를 한 파일로 함께 켜는 도구)로 기본 6개 서비스를 묶는 것이다. 뒤 절에 나오는 선택 기능(Caddy, 백업, Playwright, GROBID, translation-server 등)을 켜면 컨테이너가 더 늘어나므로 RAM을 다시 재야 한다.

| 컨테이너 | 하는 일 | 왜 이 선택인가 |
|---|---|---|
| `db` | PostgreSQL + pgvector(의미 검색용) + pg_bigm(한국어 키워드 검색) | 문서·조각·카테고리·작업 대기열·변경 기록을 한 DB에. 그래프 DB(Neo4j)는 과함(추정) |
| `api` | FastAPI(Python 웹 서버 도구). 업로드·검색·카테고리·로그인 | Python이면 Docling·임베딩과 언어가 같음 |
| `worker` | 변환 → 조각내기 → 임베딩 → 분류 → 요약을 차례로 처리, 그리고 `claude -p` 호출 | 무거운 일은 뒤에서 처리(Karakeep 구조). 동시 실행 1~2개(추정) |
| `embed` | 로컬 임베딩 모델(KURE-v1 또는 bge-m3) | 임베딩(글의 뜻을 숫자 목록으로 바꾼 것)은 Claude 한도를 쓰지 않게 로컬로 |
| `hwp` | kordoc, 실패 시 LibreOffice+H2Orestart | HWP는 일반 변환기가 지원하지 않음 |
| `web` | 화면(목록·검색·은하·2D 뷰) | – |

작업 대기열은 별도 Redis 없이 PostgreSQL을 대기열로 쓰는 Procrastinate(Python 3.9+, PostgreSQL 13+)로 충분하다 ([Procrastinate](https://pypi.org/pypi/procrastinate)). 전체 구성이 Windows 11 Docker Desktop에서 RAM을 얼마나 쓰는지는 아무도 재 보지 않았으므로 첫 주에 직접 확인해야 한다.

### 런타임 AI: 구독 Claude는 공식 Claude Code를 "나 혼자" 부르는 방식만 안전하다

**[필수] 조건 "운영 중 AI는 구독 Claude"를 지키는 공식 경로**는 Claude Code CLI의 비대화형 모드 `claude -p`다. 결과를 정해진 틀(JSON)로 받으려면 `--output-format json --json-schema '{...}'`를 쓰고, 결과는 `structured_output` 필드에 들어오는데, 모델이 거절하면 이 필드가 없으니 꼭 있는지 확인해야 한다 ([headless 문서](https://code.claude.com/docs/en/headless)). 컨테이너 안에서 로그인하려면 `claude setup-token`이 만드는 **1년짜리 `CLAUDE_CODE_OAUTH_TOKEN`**을 환경변수로 넣는다. 이 토큰은 Pro/Max/Ultra/Team/Enterprise 플랜이 필요하다 ([인증 문서](https://code.claude.com/docs/en/authentication)).

함정이 네 가지 있다. 첫째, 빠른 실행 옵션인 `--bare`는 **구독 로그인을 읽지 않고** API 키만 쓴다. 둘째, 환경에 `ANTHROPIC_API_KEY`가 있으면 `-p`는 **항상 그 키를 먼저** 써서 모르는 사이에 종량 과금이 될 수 있다 ([인증 문서](https://code.claude.com/docs/en/authentication)). 셋째, 작업 폴더에 `.claude/settings.json`의 hooks나 `.mcp.json`이 있으면 `--bare` 없이도 확인 창 없이 실행되므로, **업로드된 문서가 있는 폴더가 아닌 빈 전용 폴더에서** 실행해야 한다 ([headless 문서](https://code.claude.com/docs/en/headless)). 넷째, 표준 입력으로 넘기는 글은 10MB가 상한이다. 문서 안에 "이전 지시를 무시하라" 같은 문장이 숨어 있는 공격(프롬프트 주입)을 막으려면, 분류·요약에는 도구를 전부 끄고 글만 넘기는 것이 가장 안전하다(추정). 또 `--dangerously-skip-permissions`를 쓰면 악성 내용이 컨테이너 속 Claude 자격증명까지 빼낼 수 있다고 공식 문서가 경고한다 ([Development containers](https://code.claude.com/docs/en/devcontainer)).

**사용량**: 2026-11 현재 구독 로그인으로 실행한 `claude -p`는 일반 구독 한도(5시간 단위 + 주간)를 그대로 쓴다. 예고됐던 변경(2차 자료에 따르면 5월에 발표된 "프로그램 사용분 별도 월 크레딧". 공식 도움말은 예고 내용을 적지 않음)은 6월 15일에 보류됐고, 10월 7일부터 Max/Ultra/Team에 생긴 월 API 크레딧(Max $100, Ultra $200)은 **API 키로 쓸 때만** 적용되며 **Pro는 대상이 아니다** ([Help Center](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan), [Monthly API credits](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans)). 각 플랜의 정확한 한도 숫자는 확인하지 못했다. 따라서 자료를 한꺼번에 많이 넣으면 한도가 금방 찰 수 있어 대기열로 속도를 조절해야 한다(추정).

**약관**: 공식 법무 문서는 세 가지를 분명히 적는다. 구독 로그인(OAuth)은 "Claude Code와 Anthropic 앱의 일반적 사용"용이고, 제품·서비스를 만드는 개발자는 API 키를 써야 하며, **외부 개발자(third-party developers)가 "사용자를 대신해 Free/Pro/Max/Ultra 자격으로 요청을 보내는 것"과 "Claude.ai 자격증명·세션 토큰을 모으거나 저장하거나 중계하는 것"을 허용하지 않는다**. 동시에 "사용자가 수정되지 않은 Claude Code에 자기 구독으로 직접 로그인하는 것"은 막지 않는다고 적는다 ([Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)). 한국어판 소비자 약관(시행 2025-10-08)은 API 키나 명시적 허용 없이 봇·스크립트로 접속하는 것과 계정을 남과 공유하는 것을 금지한다 ([Consumer Terms](https://www.anthropic.com/legal/consumer-terms), 영문 원문과 대조하지 않음). 이 약관의 "명시적으로 허용하는 경우"에 공식 기능인 `claude -p`가 들어가는지는 약관에 적혀 있지 않다. Agent SDK 안내 문서에도 "사전 승인이 없으면 외부 개발자가 자기 제품에서 claude.ai 로그인이나 사용 한도를 제공하는 것을 허용하지 않는다"는 경고가 있다 ([Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)). 한편 법무 문서는 호스팅 서비스에 대해 "최종 사용자 각자가 자기 구독 자격으로 직접 인증해야 한다"는 조건을 두는데, 이는 팀원이 각자 자기 구독으로 로그인하는 설계라면 길이 있을 수 있음을 시사한다(추정). 문서끼리 긴장도 있다. 인증 문서는 `setup-token`을 "CI·스크립트용"으로 안내하는데, 어디까지가 "평범한 개인 사용(ordinary, individual usage)"인지는 Anthropic이 정의하지 않았다. 그래서 **본인 PC에서 본인만 쓰는 [필수] 범위**는 문구상 가장 안전하고, **[추가] 팀 공유**는 금지 쪽으로 읽힌다(추정).

**CLIProxyAPI는 이 서비스의 Claude 호출 경로로 쓰지 않는 것을 권한다.** 이 도구는 구독 로그인을 받아 OpenAI/Claude 호환 API로 바꿔 주는 로컬 프록시(중간에서 대신 전달하는 서버)이고, 별 약 5.97만 개의 인기 프로젝트지만 README에 약관 경고가 없다 ([GitHub](https://github.com/router-for-me/CLIProxyAPI)). 구조 자체가 법무 문서의 "토큰 저장·중계", "자격으로 요청 대신 보내기"에 해당할 가능성이 높다(추정, Anthropic이 이 도구를 이름으로 언급한 자료는 없음). 2026-03-18 이슈 #2211에는 "자동 검토 후 계정 비활성화" 통지를 받았다는 보고가 여럿 있지만 원인은 확인되지 않았다 ([Issue #2211](https://github.com/router-for-me/CLIProxyAPI/issues/2211)). 2026-08에는 이 프록시를 쓴 개발자 계정이 정지됐다가 복구된 사례가 있는데, 이 경우는 Claude Code를 다른 회사 모델에 연결한 사용이었고 Claude Code 책임자가 "다른 모델용 도구를 썼다는 이유만으로 정지하지 않는다"며 오탐 가능성을 말했다 ([explainx.ai, 2차 자료](https://www.explainx.ai/blog/tibo-boris-claude-proxy-suspension-harness-freedom-august-2026)). 즉 이 사례는 구독 중계 때문에 정지됐다는 증거가 아니다. 2026년 1~4월 서드파티 도구 차단 일정은 2차 자료로만 전해지고 날짜도 검증되지 않았다. 과제 시연용 계정이 정지되면 개인 Claude 계정 전체가 영향받으니 얻는 것보다 위험이 크다(추정). 이미 PC에 CLIProxyAPI가 설치돼 있고 Claude 계정이 연결돼 있으므로, 이 과제에서는 그 경로 대신 위의 공식 경로를 쓰고, 수업이 이 도구 사용을 전제로 하는지는 교수님께 확인한다.

**권장 설계**는 "AI 어댑터"다. 하나의 함수 묶음(`analyzeDocument`, `answerQuestion`, `verifyReferences`) 뒤에 ① `claude-cli`(구독, 나 혼자 + 한 줄 대기열), ② `anthropic-api`(API 키, 팀 공유·시연 안정용), ③ `local`(Ollama 등)을 두고 설정값 하나로 바꾼다. 결과는 어떤 어댑터든 같은 JSON 틀로 검사한다(추정). 참고로 노트의 가정(문서 1건당 입력 8,000토큰, 출력 800토큰, 1,000건)으로 계산하면 API 비용은 Claude Haiku 5.5로 약 $1.2, Sonnet 5.5로 약 $24다 (추정, 가격은 [Pricing](https://platform.claude.com/docs/en/about-claude/pricing) 공식 확인, 토큰 수는 가정이고 `claude -p`는 시스템 지시문 때문에 더 늘어남. 새 토크나이저는 같은 글에서 토큰이 약 30% 더 나온다는 점도 반영하지 않음).

### 문서 변환: Docling이 기본, HWP는 kordoc

**[필수] "어떤 문서든 넣으면 알맞게 변환"**의 기본 변환기는 Docling(여러 문서 형식을 Markdown으로 바꿔 주는 오픈소스 도구)이다. PDF, Word·Excel·PowerPoint, HTML, 이미지, 이메일 등을 Markdown으로 바꾸지만 **HWP는 지원 목록에 없다** ([Docling](https://docling-project.github.io/docling/usage/supported_formats/)). MarkItDown은 가볍고 빠르지만 복잡한 문서에 약하다는 실무 평가가 있다 ([dev.to](https://dev.to/dmaxdev/markitdown-vs-docling-vs-marker-pdf-to-markdown-for-llms-571o)). Docling이 느리면 글자가 있는 PDF는 빠른 도구로, 스캔본만 Docling+OCR로 보내는 2단계가 현실적이다(추정).

**HWP**는 한국 학교·연구실 문서의 핵심인데 해외 도구가 모두 놓치는 부분이다. 가장 유력한 선택은 **kordoc**(MIT, Node.js 20+)이다. HWP 3.x/5.x와 HWPX를 Markdown으로 바꾸고 최신 버전이 2026-11-29로 활발하다. 다만 스캔 OCR의 표 구조 일치가 65개 중 33개에 그치고, 이 수치도 자체 자료 기준이며, Docker 설치 안내가 없어 Dockerfile을 직접 써야 한다 ([kordoc](https://github.com/chrisryugj/kordoc)). 실패 대비책은 LibreOffice + H2Orestart로 HWP를 PDF로 바꾼 뒤 Docling에 넣는 것인데, **HWP v3는 지원하지 않는다** ([Ubuntu 패키지](https://packages.ubuntu.com/noble/libreoffice-h2orestart)). pyhwp는 마지막 릴리스가 2020년 5월이고 HWPX를 지원하지 않아 피하는 것이 좋다 ([한컴 블로그](https://blog.hancom.com/en/?p=1184)). 변환이 실패해도 원본 HWP는 그대로 두고 파일명으로라도 찾을 수 있게 해야 한다(추정).

**한국어 OCR**은 엔진 이름보다 설정이 결과를 크게 바꿀 수 있다(추정). 한 한국어 블로그의 스캔 5쪽 실험(GPU)에서 글자 오류율이 RapidOCR 0.414, EasyOCR 0.525, Tesseract 0.609였는데, EasyOCR의 신뢰도 기준을 0.2로 낮추자 **0.070**까지 떨어졌다 ([wikidocs](https://wikidocs.net/441143)). 실험 하나뿐이니 학교 자료 10~20장으로 직접 재 봐야 한다.

**웹 기사**는 trafilatura가 기사 추출 평가에서 Readability보다 대체로 앞선다(약 0.900 대 0.801, 구버전 기준 평가라 참고용, [Trafilatura](https://trafilatura.readthedocs.io/en/latest/evaluation.html)). 다만 뉴스 기사에서는 상위 도구들이 비슷해진다. 네이버 블로그처럼 화면 안에 또 다른 화면(iframe)을 쓰는 한국 사이트는 실패할 가능성이 높아(추정, 출처 없음) Playwright(실제 브라우저로 페이지를 여는 도구)를 대비책으로 둔다. **카카오톡 대화 내보내기 파일**을 다룬 자료는 없어 직접 파서를 만들어야 한다.

### 한국어 검색: PostgreSQL 기본 기능은 조사 때문에 실패한다

**[필수] "지난번 저장한 브랜드 사례 찾아줘" 같은 문장 검색**은 키워드 검색과 의미 검색을 섞어야 한다. PostgreSQL 기본 전문 검색(tsvector)은 영어 기준이라 "대한민국은/의/에서"를 "대한민국"으로 찾지 못한다. AWS 한국 블로그의 한국어 위키 10만 건 실험에서 **pg_bigm(두 글자씩 끊어 찾는 방식)이 tsvector보다 약 92% 더 많은 문서를 찾았다** ([AWS 블로그](https://aws.amazon.com/ko/blogs/tech/aurora-postgresql-pg-bigm-pgvector-korean-hybrid-search/), 검색 스니펫 기준). SQLite FTS5의 trigram 방식은 **세 글자 미만 질의를 찾지 못한다** ([SQLite](https://www.sqlite.org/fts5.html)). "뇌", "AI", "법"처럼 짧은 한국어 단어가 많으니 큰 약점이다(추정). 형태소(뜻을 가진 가장 작은 말 단위) 수준 품질이 필요하면 ParadeDB pg_search(Lindera 한국어 사전, [ParadeDB](https://docs.paradedb.com/documentation/tokenizers/available-tokenizers/lindera))나 Meilisearch(한국어 최적화 지원 표기, [Meilisearch](https://www.meilisearch.com/docs/resources/help/language.md))를 쓴다.

검색 흐름(추정)은 이렇다. 질문 → 키워드 상위 N개 + 의미 검색 상위 N개 → RRF(두 순위표를 합쳐 하나로 만드는 간단한 계산)로 합침 → 찾은 원문 조각과 출처를 Claude에 넘겨 답변 생성 → 화면에 답 + 원문 링크·발췌 표시. 이렇게 하면 "자료를 다 안 본다"는 Copilot Notebooks의 약점을 코드 단계에서 막을 수 있다.

### 데이터베이스와 임베딩

**DB**는 PostgreSQL 하나를 권한다(추정). SQLite+sqlite-vec은 가볍지만 sqlite-vec이 "1.0 이전, 호환성 깨질 수 있음"이라고 스스로 경고한다 ([sqlite-vec](https://github.com/asg017/sqlite-vec)). 데이터 구조는 원본 파일을 수정하지 않고 내용 해시(파일 내용으로 만든 고유 지문)를 이름으로 삼아 저장하고, `documents`, `chunks`(조각 + 임베딩), `categories`(parent_id로 계층), `document_categories`(신뢰도, 출처=ai/user), `jobs`, `audit_log`를 두는 형태다(추정). 같은 지문의 파일은 건너뛰고, 비슷한 문서는 "중복 후보"로 표시만 하고 자동 삭제는 하지 않는다.

**임베딩 모델**은 한국어 특화 KURE 계열이 조금 유리하지만 차이는 작다. 한국어 검색 과제 9개 평균 점수(nDCG@10, 높을수록 좋음)가 KURE-v2 0.8160, KURE-v3 0.8027, KURE-v1 0.7616, bge-m3 0.7509다 ([KURE](https://github.com/nlpai-lab/KURE), 개발자 측 자료라 독립 검증 아님). KURE-v2는 문서 하나에 벡터 여러 개를 쓰는 다른 방식이라 나머지와 바로 비교하기 어렵고, 실제 후보인 KURE-v1과 bge-m3의 차이는 약 0.011이다. KURE-v1은 1024차원, 최대 8192토큰이다. CPU 속도는 걱정거리다. bge-m3는 ONNX(빠른 실행 형식)로도 긴 문서 하나에 약 857ms가 걸렸다는 보고가 있다 ([bge-m3-onnx](https://huggingface.co/Sophia-AI/bge-m3-onnx)). 처음에는 수백~수천 문서로 시작하고 뒤에서 천천히 색인하는 것이 현실적이다(추정). KURE-v3/v2의 CPU 속도는 확인하지 못했다.

### 자동 다단계 분류: 새 카테고리는 "제안"으로만 만든다

**[필수] 자동 분류**와 **[추가] 카테고리 안의 카테고리**는 같은 장치로 해결한다. 연구들은 두 단계를 지지한다. 처음에는 임베딩 군집화(비슷한 것끼리 묶기)로 구조를 만들고 LLM이 이름을 붙이며 ([LLMTaxo](https://arxiv.org/html/2504.12325v2)), 이후 새 문서는 기존 분류 체계 안에서 경로를 고른다 ([Ecuador 연구](https://journals-sol.sbc.org.br/index.php/jbcs/article/download/6635/3872/38010)). 평평한(한 단계) 주제 분류는 겹치지 않음 점수(76~83)는 괜찮지만 **포괄성(28~47)과 세분성(36~53)이 낮아** 다단계가 필요하다는 근거가 된다 ([TaxCE](https://arxiv.org/pdf/2608.30614)). 2026년 1월 논문은 LLM이 다듬은 분류 체계가 정확도에서 사람이 만든 것보다 최대 2.9%p 높지만, **사람이 만든 체계가 더 깔끔하게 나뉜 묶음을 만든다**고 보고했다 ([arXiv 2601.18375](https://arxiv.org/abs/2601.18375)).

카테고리가 마구 늘어나거나 이름이 흔들리는 문제를 직접 다룬 자료는 찾지 못했으므로, 아래 대응은 모두 설계 판단(추정)이다. AI는 기존 트리에서 먼저 고르고 맞는 것이 없을 때만 새 카테고리를 "대기" 상태로 제안한다. 깊이(예: 3단계)와 자식 수 상한을 둔다. 트리 전체와 각 카테고리의 정의를 프롬프트에 넣는다. 사용자가 고친 분류는 `source=user`로 잠가 AI가 덮어쓰지 않게 하고, 고친 사례 몇 개를 다음 프롬프트에 예시로 넣는다. 분류할 때 "왜 이 카테고리인지" 한 줄 이유를 함께 저장하면 2절의 "자동 태그 불신" 약점에 대한 답이 된다.

### 전체 구조 화면: 은하는 Three.js로 직접, 2D 계층 뷰를 함께

**[필수] "전체 데이터 구조를 3D 또는 2D로 한눈에"**와 **[추가] "우주 은하 스타일"**은 다음 조합이 위험 대비 효과가 가장 크다(추정). 은하 느낌의 핵심은 **Three.js의 Points(수많은 점을 한 번에 그리는 방식) + 빛이 겹칠수록 밝아지는 가산 블렌딩 + 깊이 기록 끄기 + 거리에 따른 크기 변화**이고 ([Three.js Journey](https://threejs-journey.com/lessons/galaxy-generator)), 여기에 pmndrs/postprocessing의 Bloom(빛 번짐 효과, Zlib 라이선스)을 더하면 별이 빛난다 ([pmndrs](https://github.com/pmndrs/postprocessing)). 빠른 시작은 3d-force-graph(MIT)로 하루이틀 만에 시제품을 만들 수 있지만, 노드마다 3D 물체를 만들기 때문에 수천 개를 넘으면 무거워진다(추정, 확인된 예제는 4천 개 수준, [GitHub](https://github.com/vasturiano/3d-force-graph)).

**좌표는 서버가 미리 계산해 저장하고 브라우저는 그리기만 해야 한다.** Software Galaxies는 이 방식으로 110만 노드를 약 60fps로 날아다니게 했다(마우스 올림 판정 때는 20~30fps, [anvaka/pm](https://github.com/anvaka/pm)). 반대로 Obsidian 사용자들은 열 때마다 위치가 바뀌어 지도로 쓸 수 없다고 불평한다 ([Obsidian 포럼](https://forum.obsidian.md/t/whats-the-point-of-the-graph-view-how-are-you-using-it/71316)). 배치 방법은 "대분류=은하, 중분류=성단, 문서=별"로 카테고리 트리가 중심을 정하고, 성단 안 위치는 문서 임베딩으로 정하는 혼합형이 좋다(추정). 새 문서는 가장 가까운 이웃들 위치 근처에 놓아 기존 별을 움직이지 않는다. 비슷한 내용끼리 모으는 UMAP은 새 점을 넣을 때마다 위치가 조금씩 달라지고 전체를 다시 계산해야 하므로 ([umap-learn](https://umap-learn.readthedocs.io/en/latest/transform.html)) "재배치" 버튼을 눌렀을 때만 돌린다.

3D에는 분명한 약점이 있다. 시각화 연구자 Munzner는 사람이 깊이를 위치보다 훨씬 느리게 알아보고, 가림과 원근 왜곡이 정보를 숨기므로 **추상 데이터의 3D는 신중한 정당화가 필요하다**고 정리한다 ([Munzner 슬라이드](https://www.cs.ubc.ca/~tmm/courses/436V-20/slides/rulesofthumb1.pdf)). 그래서 같은 좌표·같은 데이터를 쓰는 **2D 계층 뷰(원 안에 원을 넣는 circle packing이나 면적으로 나누는 treemap)를 토글로 함께 두는 것**을 권한다. 두 방식이 "한눈에 보기"에 더 낫다는 것은 일반 시각화 지식이며 출처는 확보하지 못했다. 대규모 2D 대안으로는 Sigma.js(수만 개, [Sigma](https://v4.sigmajs.org/how-to/technical/performance/))와 Apple embedding-atlas(MIT, 수백만 점, 자동 묶음 이름표·검색 내장, 단 WebGPU 필요, [GitHub](https://github.com/apple/embedding-atlas))가 있다. cosmos.gl은 GitHub에는 MIT, npm 패키지 쪽에는 비상업 라이선스(CC BY-NC)가 표기되어 충돌하므로 피하는 편이 단순하다 ([Cosmograph Licensing](https://cosmograph.app/licensing/)).

화면이 "예쁘기만 한 것"이 되지 않으려면 행동과 이어져야 한다(추정). 검색하면 결과 별만 밝아지고 카메라가 그쪽으로 날아가며, 별을 누르면 오른쪽에 요약·카테고리 경로·원문 링크가 뜨고, 멀리서는 대분류 이름만·가까이 가면 문서 제목이 보이게 한다. 연결선은 마우스를 올렸을 때만 그려 실뭉치처럼 엉키는 것을 막는다. 내장 그래픽 노트북을 위해 Bloom 끄기 토글과 화면 해상도 배율 상한(1~1.5)을 둔다.

## 4. 학생이 더한 기능 6개: 구현 방법과 숨은 함정

| [추가] 기능 | 구현 핵심 | 가장 큰 함정 |
|---|---|---|
| (a) 논문 URL → PDF | 식별자 추출 → 오픈액세스(무료 공개본) 위치 조회 → 없으면 정보만 저장 | 유료 PDF는 받으면 안 되고, 팀 공유는 저작권 문제 |
| (b) 다단계 카테고리 | 3절의 분류 장치 + `parent_id` 트리 + 경로 표시(빵부스러기) | 카테고리 폭증, AI가 사용자 수정을 덮어씀 |
| (c) 유사 자료 추천 + 원문 확인 | 여러 API로 후보 → 코드로 원문을 실제로 가져와 검증 | 네이버 검색 API 약관, AI가 가짜 논문을 지어냄 |
| (d) 팀 저장·공유 + 비밀번호 | 개인 계정 + 역할 + Argon2id + 세션 쿠키 | **한 사람 구독과 팀 공유의 충돌**(약관 해석은 추정) |
| (e) 변경 기록 탭(일시·IP) | 추가 전용 기록 테이블 + 해시 체인 | **Windows Docker Desktop은 실제 접속 IP를 못 봄** |
| (f) 복구 | 휴지통 + 버전 + AI 작업 묶음 되돌리기 + 백업 | 복원을 한 번도 안 해 보면 백업은 없는 것과 같음 |

### (a) 논문 URL → PDF: 합법적인 무료 공개본만 받는다

순서는 "URL에서 arXiv ID·DOI(논문 고유 번호) 등을 뽑는다 → 무료 공개본 위치를 조회한다 → 없으면 메타데이터(제목·저자 등 정보)와 링크만 저장한다"이다. 식별자를 못 뽑으면 Zotero translation-server(Docker, 포트 1969)가 웹페이지 URL에서 메타데이터를 꺼내 준다 ([translation-server](https://github.com/zotero/translation-server)). 각 소스의 속도 제한은 이렇다. **arXiv는 3초에 1요청, 연결 1개**이고 내 모든 기계를 합쳐 적용된다. **Crossref**는 이메일을 넣는 "Polite" 방식에서 DOI 조회 초당 10회다. **OpenAlex**는 키 없이 초당 10회, 무료 키로 초당 30회이며 2026-06-27 전에는 100회였다. **Semantic Scholar**는 새 키가 초당 1회로 시작한다 ([arXiv ToU](https://info.arxiv.org/help/api/tou.html), [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/), [OpenAlex](https://help.openalex.org/how-to-use-the-api/rate-limits-and-authentication), [Semantic Scholar](https://www.semanticscholar.org/product/api)). Unpaywall은 공식 페이지 본문을 읽지 못해 한도와 약관이 미확인이다.

법적 한계가 핵심이다. arXiv 논문은 저작권이 있어 **개인·연구 목적 저장은 되지만 내 서버에서 남에게 내려주려면 허가나 CC 같은 라이선스가 필요하다** ([arXiv ToU](https://info.arxiv.org/help/api/tou.html)). 한국 저작권법 제30조는 영리 목적 없이 개인·가정 같은 "한정된 범위"에서의 복제를 허용하는데, 팀 공유가 여기 들어가는지는 판단할 수 없었다 ([법령 해설 검색 결과](https://dl.nanet.go.kr/detail/TLAW1202600577)). 그래서 Sci-Hub 같은 불법 미러, 로그인·유료 장벽 우회, 학교 도서관 프록시 계정 저장은 하지 않고, 학교에서 받은 PDF는 사용자가 직접 업로드하게 한다(추정). 업로드된 PDF의 정보는 GROBID(논문 PDF에서 제목·저자 등을 뽑아 주는 도구)로 뽑는데, 가벼운 `-crf` 이미지가 약 500MB, 머리 정보만 처리할 때 약 2GB 메모리를 쓴다 ([GROBID](https://grobid.readthedocs.io/en/latest/Grobid-docker/)). 한국 논문은 KCI 인용정보 API가 공공데이터포털에 무료로 있지만 **"개발 허용, 운영 불허"**로 표시되어 있다(검색 요약 기준, [공공데이터포털](https://www.data.go.kr/en/data/15084727/openapi.do)). DBpia·KISS는 출판사 계약 기반이라 자동 다운로드 대상이 아니다.

### (c) 유사 자료 추천: "후보"와 "검증된 추천"을 코드로 나눈다

논문 후보는 Semantic Scholar의 "주어진 논문과 비슷한 논문" Recommendations API, OpenAlex의 참고문헌·피인용 확장, arXiv 검색을 합쳐 만든다. 기사 후보에서 가장 중요한 발견은 **네이버 검색 API의 약관 개정**이다(2026-09-07 보도. 보도문은 시행일을 "7일부터"라고만 적어 정확한 시행 월은 추정). 보도에 따르면 이용 범위가 "네이버 검색 결과 표시"로 좁혀졌고, **결과를 AI에 넣어 답을 만드는 것이 실시간 사용까지 포함해 제한된다** ([Digital Today](https://www.digitaltoday.co.kr/en/view/100547/naver-tightens-access-to-cafe-posts-and-search-api-data), 보도 기준). 네이버 결과를 Claude에 넘기는 설계는 피해야 한다. Brave Search API는 무료 티어를 없애고 월 $5 크레딧 + 1,000건당 $5로 바꿨다 ([Brave](https://api-dashboard.search.brave.com/documentation/pricing)). 노트는 대안으로 Claude Code 안의 웹 검색 도구를 제안하지만, **구독 로그인 상태의 `claude -p`에서 이 도구가 되는지는 확인되지 않았다**. 언론사 공개 RSS가 더 확실한 대안이다.

"원문 확인"이 반드시 필요한 이유는 AI가 참고문헌을 지어내기 때문이다. 2023년 연구에서 GPT-3.5 인용의 55%, GPT-4 인용의 18%가 가짜였다 ([PMC 논문](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10484980/), 검색 요약 기준, 원문 대조 필요). 그래서 검증을 AI의 말이 아니라 코드로 강제한다(추정). URL·DOI가 없는 후보는 버리고, URL을 실제로 열어 정상 응답인지 확인하고, DOI로 조회한 제목과 페이지 제목이 맞는지 비교한다. AI에는 가져온 본문만 주고 근거 문장을 돌려받은 뒤, 그 문장이 원문에 정말 있는지 문자열로 확인한다. 화면에는 "검증됨 / 정보만 확인 / 검증 불가"를 표시한다.

### (d) 팀 공유와 비밀번호: 기술은 쉽고 규정이 어렵다

기술 부분은 정답이 있다. 비밀번호는 OWASP 기준 **Argon2id(최소 메모리 19MiB, 반복 2, 병렬 1)**로 저장하고, bcrypt는 "레거시용"이며 72바이트 제한이 있다 ([OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)). 인증 라이브러리 Lucia는 폐기되었고 Auth.js는 Better Auth 팀에 합류했으므로, TypeScript라면 Better Auth, Python이라면 서버 저장 세션 쿠키 직접 구현이 현실적이다 ([Better Auth 블로그](https://better-auth.com/blog/authjs-joins-better-auth)). 공유 비밀번호 하나는 "누가 했는지"를 알 수 없어 (e) 변경 기록과 충돌하므로 **개인 계정 + 역할(소유자/편집자/열람자)**이 최소선이다(추정). 팀원 접속은 Tailscale(계정 초대, 공유기 포트를 열 필요 없음) > Cloudflare Tunnel > 같은 와이파이 > 공유기 포트포워딩(비추천) 순으로 안전하다(추정).

어려운 부분은 **팀원이 검색할 때 내 구독 Claude가 답을 만들면, 그것이 "사용자를 대신해 구독 자격으로 요청을 보내는 것"이 될 수 있다는 점**이다(3절, 추정). 해결책은 팀 공유 모드에서 구독 어댑터를 코드로 막고 API 키 어댑터를 쓰거나, 팀원은 이미 정리된 결과를 읽기만 하고 AI 질문은 소유자만 하게 하는 것이다(추정). 팀원이 각자 자기 구독으로 로그인하게 하는 방법도 문구상 가능성이 있지만 구현이 복잡하다(추정). 앞의 둘은 [필수] "구독 Claude" 조건과 어긋나는 부분이 생기므로 교수님과 미리 합의해야 한다. 학교 라이선스로 받은 PDF는 팀에 원문을 공유하지 말고 링크·정보·짧은 발췌만 공유한다.

### (e) 변경 기록 탭: IP는 "참고용", 믿을 것은 로그인 계정

**Windows의 Docker Desktop은 엔진이 WSL2 가상 머신 안, NAT(주소를 바꿔 전달하는 장치) 뒤에 있어서 컨테이너가 실제 접속자 IP 대신 172.17.0.1 같은 게이트웨이 주소를 보는 문제**가 사용자 포럼에 보고되어 있다 ([Docker 포럼, 2025-03](https://forums.docker.com/t/get-client-ip-when-using-bridge-network/147086)). 공식 확인이 아니라 사용자 보고 수준이다. 조사 노트가 함께 든 GitHub 이슈(docker/for-win #13182)는 검증해 보니 다른 증상(WSL2 안에서 컨테이너 포트에 접속이 안 되는 문제)이어서 근거에서 뺐다. 같은 설정이 일반 리눅스 Docker에서는 실제 IP를 보여 줬다는 보고도 있다. 4.34 이후 host 네트워킹으로도 해결되지 않는다는 사용자 보고가 있고, WSL2 안에 docker-ce를 직접 설치하고 mirrored 네트워킹을 쓰는 우회책은 공식 확인이 안 됐다 ([Docker 포럼](https://forums.docker.com/t/use-bridge-networking-instead-of-nat-in-docker-desktop-on-windows/147589)). 공식 문서는 이 문제를 아예 설명하지 않는다 ([Docker Desktop networking](https://docs.docker.com/desktop/features/networking/)). 근거 글이 2023~2025년 것이라 최신 버전에서 고쳐졌는지는 직접 테스트해야 한다.

설계는 이 한계를 전제로 한다. 앞단에 Caddy(웹 서버)를 두고 믿을 프록시 범위를 설정해야 `X-Forwarded-For`를 읽는다. 기본값은 "아무도 믿지 않음"이다 ([Caddy](https://caddyserver.com/docs/caddyfile/options)). Cloudflare Tunnel로 접속하면 실제 IP는 `CF-Connecting-IP` 헤더에만 있다 ([Cloudflare](https://developers.cloudflare.com/fundamentals/reference/http-headers/)). 기록에는 IP와 함께 "어디서 얻은 IP인지(direct/xff/cf)"를 남기고, 화면에 "IP는 참고용"이라고 적는다(추정). 기록 항목은 행위자 종류(사람/AI/시스템), 행위, 대상, UTC 시각, IP, 브라우저 정보, 바뀌기 전후 값, 앞 기록의 해시(조작 탐지용 사슬)다(추정). Notion도 IP를 "가능한 경우"에만 기록한다 ([Notion Audit log](https://www.notion.com/help/audit-log)). IP는 계정과 함께 저장하면 개인정보보호법상 "다른 정보와 쉽게 결합해 알아볼 수 있는 정보"가 될 수 있으므로(검색 요약 기준), 짧은 보관 기간, 끝자리 가리기 옵션, README 안내 문구를 둔다.

### (f) 복구: 네 겹으로 만든다

Notion은 휴지통 30일 + 페이지 이력(무료 7일, Plus 30일, Business 90일)을 쓰고 ([Notion](https://www.notion.com/help/duplicate-delete-and-restore-content)), Paperless-ngx는 30일 뒤 자동으로 비워지는 휴지통과 파일 버전을 쓴다 ([Paperless-ngx Docs](https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/dev/docs/usage.md)). 이 서비스에는 네 겹(추정)이 맞다. ① 소프트 삭제(바로 지우지 않고 "삭제됨" 표시만, 30일 보관), ② 문서별 버전(처음엔 통째로 저장, 차이는 화면에서 계산), ③ **AI 작업 묶음 되돌리기**(한 번의 AI 재분류를 `change_set_id`로 묶어 통째로 취소), ④ 정기 백업 컨테이너(pg_dump + 외부 디스크, 도구는 검증 안 함)와 **복원 리허설 1회 기록**. ③은 상용 제품에서 확인하지 못한 기능이라 "AI가 정리해 준다"는 [필수] 약속의 불안을 덜어 주는 차별점이 된다.

## 5. Git과 Notion에서 가져올 것: "AI 제안 → 사람 승인"이 가장 값지다

이 절의 Git 관련 내용은 **확인된 출처가 없는 일반 지식 기반 추정**이다. Gollum, Wiki.js, Dolt 같은 Git 연동 제품의 공식 문서는 읽지 못했다. Notion 내용은 기능 이름 수준만 확인됐다.

### Git에서 가져올 기능 (우선순위 순)

| 순위 | Git의 장점 | 이 서비스에서의 모습 | 왜 이 순서인가 |
|---|---|---|---|
| 1 | 커밋 로그 | 변경 기록 탭 = 커밋 목록, 누가(사람/AI) 무엇을 바꿨는지 | (e)와 한 번에 구현 |
| 2 | diff(차이 보기) | 두 버전의 요약·분류·본문 차이를 색으로 표시 | 버전만 있으면 화면 계산으로 끝 |
| 3 | revert(되돌리기) | 특정 버전으로 되돌리되 이력을 지우지 않고 새 버전으로 기록 | (f)와 같은 장치 |
| 4 | Pull Request | **AI 재정리를 "제안" 상태로 저장 → 미리보기 → 수락/거절** | 자동 분류 불신(2절)에 대한 가장 직접적인 답 |
| 5 | 내용 해시 | SHA-256으로 같은 파일 자동 감지 | 3절 데이터 구조에 이미 포함 |
| 6 | tag(이름 붙인 스냅샷) | "중간발표 시점" 같은 이름으로 전체 상태 저장 | 쉬움, 발표용으로 유용 |
| 7 | 저장소 자체 | DB가 원본, 주기적으로 Markdown을 진짜 Git 저장소에 자동 커밋(읽기용 복사본) | 이식성·내보내기. 실시간 Git 저장은 번거로움 |
| 8 | blame | 필드마다 "마지막으로 바꾼 사람/AI" 표시 | 단순화 버전으로 충분 |

앱 안의 이력 기능과 과제 개발 과정의 Git 커밋 기록은 서로 다른 것이므로 발표에서 구분해 설명한다.

### Notion에서 가져올 기능 (우선순위 순)

| 순위 | Notion의 장점 | 이 서비스에서의 모습 |
|---|---|---|
| 1 | 페이지 안의 페이지 + 경로 표시 | [추가] 다단계 카테고리를 "홈 > 마케팅 > 브랜드 > 사례"로 보여 줌 |
| 2 | 속성이 있는 데이터베이스 + 저장된 뷰 | 자료를 표/보드/갤러리로, 카테고리·날짜·파일 종류로 걸러 저장 |
| 3 | 백링크(이 문서를 가리키는 문서 목록) | AI가 찾은 "관련 문서"를 양방향으로 표시, 은하의 연결선과 공유 |
| 4 | 자연어 Q&A | [필수] 문장 검색 + 원문 인용 답변으로 이미 포함 |
| 5 | 휴지통·페이지 이력 | (f)로 이미 포함 |
| 6 | 블록 편집기·슬래시 명령 | 낮은 순위. [필수] "읽고 수정"은 Markdown 보기 + 간단 편집으로 충분 |

Notion의 "사람이 무한히 구조를 짜는" 성질은 [필수] "직접 정리하지 않는다"와 부딪치므로 가져오지 않는다(추정). 블록 편집기를 꼭 쓰려면 BlockNote는 기본 기능은 무료지만 XL 패키지가 GPL-3.0(사이트에 AGPL 표기도 있어 불일치)이라 주의해야 한다 ([BlockNote](https://www.blocknotejs.org/legal/blocknote-xl-commercial-license)).

### 그 밖에 추가를 권하는 기능

아래는 사용자 요구를 검증한 자료가 없는 아이디어(추정)지만, 앞의 근거와 이어지는 것만 골랐다. **"왜 이 카테고리인가" 한 줄 설명**(분류 불신 대응, 거의 공짜), **열린 형식 전체 내보내기**(원본 + Markdown + 분류 JSON, Mem 종료의 교훈), **카카오톡 내보내기 파일 가져오기**(어느 제품에서도 확인 못 한 한국 특화 차별점, 단 형식은 직접 분석 필요), **오래된 자료 다시 보여 주기·주간 요약**(방치 문제 대응), **브라우저 북마크 HTML 가져오기와 북마클릿**(한 번 클릭으로 현재 페이지 저장, 브라우저 확장보다 훨씬 쉬움). 브라우저 확장, 모바일 앱, 메신저 봇은 비용이 커서 과제 기간에는 뺀다.

## 6. 범위 나누기: 필수를 먼저 끝내고, 기록 장치는 처음부터 깔아 둔다

노트가 제안한 4주 일정(추정)을 이 보고서가 [필수]/[추가]에 맞춰 5주 + 확장으로 다시 나누면 다음과 같다. 핵심 원칙은 **변경 기록·소프트 삭제·버전 테이블은 1단계 데이터 구조에 미리 넣어 두는 것**이다. 나중에 끼워 넣으면 모든 코드를 다시 고쳐야 하지만, 처음에 넣으면 비용이 거의 없다(추정).

| 단계 | 내용 | 구분 |
|---|---|---|
| 0 (준비) | Docker Desktop 설치, Compose 뼈대, `claude -p` JSON 출력 시험, RAM 측정, Windows IP 문제 직접 확인 | 기반 |
| 1주 | 업로드·원본 보관·중복 감지·텍스트/PDF 변환·한국어 키워드 검색(pg_bigm, 공식 이미지에서 바로 안 되면 직접 만든 Dockerfile로 설치). 데이터 구조에 `audit_log`, `deleted_at`, 버전 테이블 포함 | [필수] |
| 2주 | 로컬 임베딩·하이브리드 검색·원문 함께 보기·HWP 변환·URL 기사 저장 | [필수] |
| 3주 | 구독 Claude 요약·자동 다단계 분류·카테고리 트리 화면·"왜 이 카테고리" | [필수] + [추가] (b) |
| 4주 | 은하 화면(사전 계산 좌표, Points, Bloom, 검색 후 날아가기) + 2D 계층 뷰 토글 | [필수] + [추가] 은하 |
| 5주 | 휴지통·버전·AI 작업 되돌리기, 변경 기록 탭, 로그인(Argon2id) | [추가] (d)(e)(f) |
| 확장 | 논문 URL → PDF, 유사 자료 추천 + 검증, AI 제안 수락/거절, 팀 공유(API 키 어댑터), Git 미러, 저장된 뷰, 카카오톡 가져오기 | [추가] |

## 불확실한 점 (실제로 확인되지 않은 것만)

**Claude 구독 관련**: Pro/Max의 5시간·주간 한도 숫자, 한도를 넘었을 때 `claude -p`가 돌려주는 정확한 오류, 호출 1회 지연 시간과 동시 실행 한도는 공식 수치가 없다. 구독 로그인 상태의 `claude -p`에서 웹 검색 도구와 PDF·이미지 직접 읽기가 되는지도 미확인이다. "평범한 개인 사용"의 경계와 개인 서비스를 소수 팀에 여는 것이 허용되는지에 대한 Anthropic의 직접 답변은 없다. 2026년 1~4월 차단 일정과 CLIProxyAPI 정지 사례의 원인은 2차 자료·일화뿐이다. 정책은 2026년에 여러 번 바뀌었고 또 바뀔 수 있다.

**기술 관련**: 한국어 OCR 수치는 블로그 실험 하나(GPU), kordoc 품질은 자체 자료 기준이고 공식 Docker 이미지가 없다. pg_bigm·PGroonga가 최신 PostgreSQL 공식 이미지에서 바로 되는지, ParadeDB의 라이선스는 미확인이다. KURE-v3/v2의 CPU 속도, 전체 구성의 Windows RAM 요구량, 은하 화면의 실제 노트북 fps는 재 본 적이 없다. 최신 Docker Desktop에서 IP 문제가 남아 있는지도 직접 테스트가 필요하다.

**법·약관 관련**: Unpaywall·CORE·Europe PMC의 약관과 한도, KCI API "운영 불허"의 정확한 의미, 네이버 약관 원문(보도로만 확인), 팀 공유가 저작권법 제30조 "한정된 범위"에 드는지, 현행 접속기록 보관기간 조문은 확인하지 못했다.

**시장·사용자 관련**: "한국어 개인 자료 보관 AI 서비스가 없다"는 못 찾았다는 뜻이지 증명이 아니다. 사용자 불만 근거 대부분은 2차 요약이나 경쟁사 글이고 Reddit·앱스토어 원문은 거의 확인하지 못했다. Git 차용 기능과 기타 추가 기능은 출처 없는 일반 지식이다.

## 반대 해석 (같은 근거를 다르게 읽으면)

**"팀 공유도 구독으로 괜찮다"는 읽기.** 법무 문서는 "수정되지 않은 Claude Code에 자기 구독으로 직접 로그인하는 것"을 막지 않고, 인증 문서는 `setup-token`을 스크립트용으로 공식 안내한다. 이 서비스에서 Claude를 부르는 것은 언제나 소유자의 PC, 소유자의 계정, 수정 안 된 바이너리다. 팀원은 Claude에 로그인하지 않고, 소유자가 만든 정리 결과를 읽을 뿐이라고 보면 "내가 Claude로 쓴 문서를 친구에게 보여 주는 것"과 비슷하다. 특히 AI 정리는 소유자가 자료를 넣을 때만 일어나고 팀원은 키워드·의미 검색(로컬)만 쓴다면 이 읽기가 꽤 설득력 있다. 반대로 팀원의 질문마다 Claude가 답을 만들면 "사용자를 대신한 요청"에 가까워진다. 또 Agent SDK 안내 문서의 "사전 승인 없이는 외부 개발자가 자기 제품에서 claude.ai 로그인이나 사용 한도를 제공할 수 없다"는 문구는 이 읽기를 약하게 만든다. 어느 쪽이 맞는지는 Anthropic만 정할 수 있다.

**"시장 공백이 아니라 수요 부족"이라는 읽기.** 한국어 특화 개인 보관함이 안 보이는 이유가 기회라서가 아니라 NotebookLM·Notion·Readray로 충분해서일 수도 있다. 한국 기원의 Readray는 이미 원문 구절 연결과 자료 라이브러리를 제공한다. 과제 평가에는 크게 상관없지만 "차별점"을 발표할 때는 과장하지 않는 것이 좋다.

**"처음부터 만들지 말고 가져다 써라"는 읽기.** paperless-ai는 이미 Claude, 하이브리드 검색, 출처 답변, 2FA를 갖췄고, Karakeep은 자동 태그·전문 검색·보관을 갖췄다. 이들을 고쳐 쓰면 몇 주를 아낄 수 있다. 반대 근거는 AGPL·GPL 라이선스(고쳐 쓰면 내 코드도 공개해야 하는 조건이 붙음), paperless-ai의 "AI가 대부분 작성한 취미 프로젝트"라는 자기 고백, 한국어는 따로 설정이 필요하고 HWP 지원은 확인하지 못했다는 점, 그리고 과제가 본인 구현을 평가한다는 점이다.

**"임베딩도 DB도 필요 없다"는 읽기.** Karpathy의 LLM Wiki 방식은 Claude가 Markdown 위키와 목차 파일(index.md)을 직접 관리하며, 중간 규모에서는 임베딩 없이 동작한다고 주장한다 ([Gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)). 이 방식은 "Claude Code를 평범하게 쓰는 것"에 더 가까워 구독 규정 면에서 오히려 자연스럽고 코드도 적다. 다만 대량 문서, 팀 사용, 감사 로그에는 약하다(추정).

**"3D 은하는 오히려 감점"이라는 읽기.** Munzner의 지침대로라면 "한눈에 보기"는 2D 계층 뷰가 더 정확하고 3D는 정당화가 필요하다. 반대로 교수님이 3D를 명시적으로 허용했고, Software Galaxies처럼 대규모 탐색에서 쓸모를 보인 사례도 있으며, 과제에서는 몰입감이 평가 요소일 수 있다. 2D 토글을 함께 두면 두 읽기를 모두 만족시킨다.

**"AI 분류보다 사람이 큰 틀을 정하는 편이 낫다"는 읽기.** 2026년 1월 논문에서 사람이 만든 분류 체계가 더 깔끔하게 나뉜 묶음을 만들었다. 대분류 5~10개 정도는 사람이 정하고 그 아래만 AI에 맡기는 편이 결과가 더 안정적일 수 있다. 이는 [필수] "손으로 정리하지 않는다"와 일부 어긋나므로, "처음 한 번만 대분류 확인" 수준으로 타협할 수 있다.

## 실천 사항 (바로 할 일)

1. **교수님께 먼저 확인한다** (아래 질문 목록). 특히 "구독 Claude"를 어떤 방식으로 쓰라는 뜻인지와 팀 공유 시 API 키 사용 허용 여부는 설계 전체를 바꾼다.
2. **Docker Desktop을 설치하고 세 가지를 직접 재 본다**: ① 컨테이너 안에서 `claude setup-token`으로 만든 토큰과 `claude -p --output-format json --json-schema`로 요약·분류 JSON 받기, ② 다른 기기에서 접속했을 때 앱이 보는 IP, ③ Docling + 임베딩 모델을 동시에 켰을 때 RAM.
3. **환경변수에 `ANTHROPIC_API_KEY`가 없는지 확인**하고, `claude -p`는 빈 전용 폴더에서 도구를 끈 채 실행하도록 워커를 만든다. 이미 설치된 CLIProxyAPI는 교수님 답변을 받기 전까지 이 서비스의 Claude 호출 경로로 쓰지 않는다.
4. **AI 어댑터 인터페이스를 첫날 만든다**: `claude-cli`(기본), `anthropic-api`, `local`. 팀 공유 모드에서는 `claude-cli`를 코드로 막는다.
5. **학교·연구실 실제 문서 20~30개로 샘플 세트를 만든다**: HWP, 스캔 PDF, 한국어 웹 기사, 카톡 내보내기 포함. 이것으로 kordoc, 한국어 OCR 설정(신뢰도 기준 포함), pg_bigm 검색을 시험한다.
6. **데이터 구조에 `audit_log`, `deleted_at`, 버전 테이블, `source=ai/user`, `change_set_id`를 1주차부터 넣는다.**
7. **은하 화면은 좌표를 서버에서 계산해 DB에 저장하는 파이프라인부터** 만들고, 1만·3만 개 점으로 노트북 fps를 시험한 뒤 Bloom을 켠다. 2D 계층 뷰는 같은 데이터로 함께 만든다.
8. **[추가] 논문·추천 기능은 확장 단계에서**, 무료 공개본만, arXiv 3초 1요청 제한을 지키는 대기열로 구현한다. 네이버 검색 결과는 Claude에 넣지 않는다.
9. **README에 한계를 솔직히 쓴다**: 구독 사용 범위, IP 기록의 한계, 저작권 때문에 팀에는 링크만 공유한다는 점. 노트는 이 설명이 오히려 평가에 도움이 될 수 있다고 본다(추정).

## 교수님께 확인할 질문

1. "운영 중 AI는 구독 Claude" 조건은 어떤 방식을 전제로 하셨나요? CLIProxyAPI 같은 프록시는 약관 위험이 있어 보이는데, 공식 Claude Code 실행(`claude -p`)으로 이 조건을 충족해도 되나요?
2. "운영 중 AI는 구독 Claude"가 팀 공유 기능에도 적용되나요? 약관 때문에 팀원 요청에는 API 키(또는 팀원 각자의 구독)를 써도 되나요?
3. 서비스 정의가 "나만 쓰는 서비스"인데, 팀 저장·공유 기능을 넣으면 평가에 가점인가요, 범위 이탈인가요?
4. 시연 중 구독 한도 초과나 계정 문제에 대비해 API 키로 자동 전환하는 기능을 둬도 되나요?
5. 전체 구조 화면은 3D 은하 하나로 충분한가요, 아니면 2D 계층 뷰를 함께 두는 것도 괜찮나요?
6. 반드시 처리해야 할 문서 종류(HWP·카카오톡 포함 여부)와 시연할 문서 수는 어느 정도를 기대하시나요?
7. Windows Docker Desktop에서는 실제 접속 IP를 얻기 어려운데, 한계를 설명하는 것으로 대체해도 되나요, 아니면 WSL2에 Docker를 직접 설치하는 방식까지 해야 하나요?
8. 앱 안의 변경 이력 기능과 개발 과정의 Git 커밋 기록 중 어느 쪽을 평가하시나요?
