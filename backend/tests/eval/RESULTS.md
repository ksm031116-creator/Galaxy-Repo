# FR20 채점 결과

`GA_LANE=ai scripts/test.sh fr20` 출력 (2026-11-30, 브랜치 feature/search-ai). **합성 자료라서 낙관적인 값이다.** 아래 "한계"를 함께 읽는다.

## 키워드만 (뜻 검색 모델 없음)

- 자료 102건, 질문 20개
- **hit@5: 20 / 20** (통과 기준 16)
- **짧은 검색어: 5 / 5** 결과에 나옴
- 참고(점수 밖) 바꿔 말한 질문: 5 / 5 위 5 안

| 질문 | 정답 | 등수 | 위 5 | 위 3개 결과 |
|---|---|---|---|---|
| 지난번에 저장한 브랜드 리뉴얼 사례 좀 찾아줘 | brand_renewal | 1 | O | brand_renewal, filler_15_1, filler_08_1 |
| 제주도 갔을 때 맛있었던 고기집이 어디였지 | jeju_trip | 1 | O | jeju_trip, kimchi_stew, filler_23_0 |
| 전셋집 계약하기 전에 확인해야 할 것들 | lease_checklist | 1 | O | lease_checklist, ai_tools, filler_02_0 |
| 파이썬에서 리스트를 원하는 기준으로 정렬하는 법 | python_sort | 1 | O | python_sort, python_dict |
| 아이가 열이 날 때 집에서 어떻게 해야 해 | child_fever | 1 | O | child_fever, fine_dust, filler_20_2 |
| 회의에서 정한 다음 분기 마케팅 예산이 얼마였지 | q3_marketing_meeting | 1 | O | q3_marketing_meeting |
| 김치찌개 맛있게 끓이는 방법 | kimchi_stew | 1 | O | kimchi_stew, jeju_trip |
| 도커 컨테이너가 자꾸 재시작될 때 해결법 | docker_restart | 1 | O | docker_restart |
| 연말정산에서 병원비 공제 받는 기준 | tax_medical | 1 | O | tax_medical, filler_08_0, labor_law |
| 강아지 산책할 때 조심할 점 | dog_walk | 1 | O | dog_walk |
| 트랜스포머 논문에서 어텐션을 어떻게 계산하는지 | transformer_paper | 1 | O | transformer_paper |
| 달리기를 처음 시작하는 사람의 훈련 계획 | running_plan | 1 | O | running_plan, filler_02_0, filler_07_0 |
| 반도체 수출이 줄어든 이유를 다룬 기사 | semiconductor_news | 1 | O | semiconductor_news |
| 신입 사원 첫 주에 해 줄 온보딩 목록 | onboarding | 1 | O | onboarding |
| 햇빛 적은 집에서도 키우기 쉬운 식물 | houseplants | 1 | O | houseplants |
| 고객이 불만을 말할 때 응대하는 말투 | complaint_script | 1 | O | complaint_script, brand_renewal, python_sort |
| 미세먼지 심한 날 건강 챙기는 법 | fine_dust | 1 | O | fine_dust |
| 중고차 살 때 꼭 봐야 하는 서류 | used_car | 1 | O | used_car, labor_law |
| 영어 회화 실력을 늘리는 하루 공부 루틴 | english_routine | 1 | O | english_routine, running_plan, tax_medical |
| 프로젝트 일정이 늦어질 때 상사에게 보고하는 방법 | delay_report | 1 | O | delay_report |

| 짧은 검색어 | 정답 | 등수 | 결과 수 |
|---|---|---|---|
| AI | ai_tools | 1 | 1 |
| 법 | labor_law | 1 | 1 |
| 차 | used_car | 1 | 1 |
| 세금 | tax_medical | 1 | 1 |
| 앱 | app_dev | 2 | 2 |

| 참고: 바꿔 말한 질문 | 정답 | 등수 | 위 5 | 위 3개 결과 |
|---|---|---|---|---|
| 세 들어 살 집의 보증금을 지키려면 | lease_checklist | 1 | O | lease_checklist, tax_medical, filler_17_1 |
| 애가 몸이 뜨거울 때 대처 | child_fever | 1 | O | child_fever, dog_walk, filler_23_0 |
| 새로 온 동료 적응 돕기 | onboarding | 1 | O | onboarding, brand_renewal, q3_marketing_meeting |
| 공기가 탁한 날 바깥 활동 | fine_dust | 1 | O | fine_dust, filler_06_1 |
| 주인 바뀐 회사 이미지 바꾸기 | brand_renewal | 1 | O | brand_renewal, q3_marketing_meeting, lease_checklist |

## 한계

- 질문과 자료를 같은 작성자(이 작업의 Claude)가 썼다. 질문이 자료의 낱말을 상당 부분 함께 쓰므로 키워드 검색에 유리하다. "바꿔 말한" 참고 질문도 핵심 낱말(보증금, 적응, 바깥, 이미지)이 하나씩은 겹친다. 그래서 20/20은 **상한에 가까운 값**이다.
- 자료는 짧다(대부분 조각 1~3개). 긴 문서에서 조각이 많아지면 흔한 묶음 때문에 순위가 더 흔들릴 수 있다.
- 뜻 검색(모델)은 이 작업 줄에 없어 재지 못했다. Embedder가 붙은 뒤 "뜻만", "합친 것"을 다시 잰다(설계 §8.5).
- 실제 문서(S2의 `samples/`)로 다시 재야 FR20 통과를 주장할 수 있다.
- 규칙 조정은 일반 규칙 하나뿐이다: 키워드 조각은 1등 조각 점수의 35% 이상만 쓴다(질문별 조정 없음). 이 규칙은 단위 테스트에서 "흔한 묶음 하나(`다␣`)만 겹친 조각 두 개가 RRF의 여러 조각 보너스로 정답을 이기는" 경우를 보고 넣었다.
