# mock-v1 · Mock 규칙 시연 · 모델 성능 평가 제외

2026-12-19T12:02:29.003866+00:00
계획 30건 · 완료
API 호출 슬롯 0회 · 중단으로 확인 불가 0회

평가식과 제한 사항은 [실험 계획](../../REPORT.md)을 참고한다.

## all

|방법|n|PASS/FAIL/UNKNOWN/ERROR|최초 %|최종 %|차이 %p|회복 %|요구 충족 %|평균 ms|중앙 ms|P95 ms|수정 평균|호출|입력 토큰|출력 토큰|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|A|30|0/30/0/0|0.0|0.0|0.0|0.0|0.0|19.52|13.235|55.99|0|0|—|—|
|C|30|30/0/0/0|0.0|100.0|100.0|100.0|0.0|47.2|39.575|85.97|1|0|—|—|
|B|30|30/0/0/0|0.0|100.0|100.0|100.0|0.0|59.82|52.38|89.72|1.667|0|—|—|

## evaluable

|방법|n|PASS/FAIL/UNKNOWN/ERROR|최초 %|최종 %|차이 %p|회복 %|요구 충족 %|평균 ms|중앙 ms|P95 ms|수정 평균|호출|입력 토큰|출력 토큰|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|A|30|0/30/0/0|0.0|0.0|0.0|0.0|0.0|19.52|13.235|55.99|0|0|—|—|
|C|30|30/0/0/0|0.0|100.0|100.0|100.0|0.0|47.2|39.575|85.97|1|0|—|—|
|B|30|30/0/0/0|0.0|100.0|100.0|100.0|0.0|59.82|52.38|89.72|1.667|0|—|—|

## easy

|방법|n|PASS/FAIL/UNKNOWN/ERROR|최초 %|최종 %|차이 %p|회복 %|요구 충족 %|평균 ms|중앙 ms|P95 ms|수정 평균|호출|입력 토큰|출력 토큰|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|A|10|0/10/0/0|0.0|0.0|0.0|0.0|0.0|30.6|20.995|84.61|0|0|—|—|
|C|10|10/0/0/0|0.0|100.0|100.0|100.0|0.0|57.8|48.185|128.55|1|0|—|—|
|B|10|10/0/0/0|0.0|100.0|100.0|100.0|0.0|65.82|52.745|114.72|1|0|—|—|

## normal

|방법|n|PASS/FAIL/UNKNOWN/ERROR|최초 %|최종 %|차이 %p|회복 %|요구 충족 %|평균 ms|중앙 ms|P95 ms|수정 평균|호출|입력 토큰|출력 토큰|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|A|10|0/10/0/0|0.0|0.0|0.0|0.0|0.0|16.05|12.46|48.0|0|0|—|—|
|C|10|10/0/0/0|0.0|100.0|100.0|100.0|0.0|42.71|38.52|73.83|1|0|—|—|
|B|10|10/0/0/0|0.0|100.0|100.0|100.0|0.0|59.29|53.305|88.3|2|0|—|—|

## hard

|방법|n|PASS/FAIL/UNKNOWN/ERROR|최초 %|최종 %|차이 %p|회복 %|요구 충족 %|평균 ms|중앙 ms|P95 ms|수정 평균|호출|입력 토큰|출력 토큰|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|A|10|0/10/0/0|0.0|0.0|0.0|0.0|0.0|11.92|11.73|16.26|0|0|—|—|
|C|10|10/0/0/0|0.0|100.0|100.0|100.0|0.0|41.09|36.95|85.97|1|0|—|—|
|B|10|10/0/0/0|0.0|100.0|100.0|100.0|0.0|54.35|51.545|89.72|2|0|—|—|

## general

|방법|n|PASS/FAIL/UNKNOWN/ERROR|최초 %|최종 %|차이 %p|회복 %|요구 충족 %|평균 ms|중앙 ms|P95 ms|수정 평균|호출|입력 토큰|출력 토큰|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|A|15|0/15/0/0|0.0|0.0|0.0|0.0|0.0|24.17|13.91|84.61|0|0|—|—|
|C|15|15/0/0/0|0.0|100.0|100.0|100.0|0.0|53.23|38.57|128.55|1|0|—|—|
|B|15|15/0/0/0|0.0|100.0|100.0|100.0|0.0|63.82|54.43|114.72|1.667|0|—|—|

## challenge

|방법|n|PASS/FAIL/UNKNOWN/ERROR|최초 %|최종 %|차이 %p|회복 %|요구 충족 %|평균 ms|중앙 ms|P95 ms|수정 평균|호출|입력 토큰|출력 토큰|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|A|15|0/15/0/0|0.0|0.0|0.0|0.0|0.0|14.87|13.08|22.03|0|0|—|—|
|C|15|15/0/0/0|0.0|100.0|100.0|100.0|0.0|41.17|39.75|50.54|1|0|—|—|
|B|15|15/0/0/0|0.0|100.0|100.0|100.0|0.0|55.83|51.31|89.72|1.667|0|—|—|

## 실패·미판정 및 명시 요구 미충족

- E01 A · FAIL · NO_PATH · 요구 충족 False
- E01 C · PASS · NO_PATH · 요구 충족 False
- E01 B · PASS · NO_PATH · 요구 충족 False
- E02 A · FAIL · NO_PATH · 요구 충족 False
- E02 C · PASS · NO_PATH · 요구 충족 False
- E02 B · PASS · NO_PATH · 요구 충족 False
- E03 A · FAIL · NO_PATH · 요구 충족 False
- E03 C · PASS · NO_PATH · 요구 충족 False
- E03 B · PASS · NO_PATH · 요구 충족 False
- E04 A · FAIL · NO_PATH · 요구 충족 False
- E04 C · PASS · NO_PATH · 요구 충족 False
- E04 B · PASS · NO_PATH · 요구 충족 False
- E05 A · FAIL · NO_PATH · 요구 충족 False
- E05 C · PASS · NO_PATH · 요구 충족 False
- E05 B · PASS · NO_PATH · 요구 충족 False
- E06 A · FAIL · NO_PATH · 요구 충족 False
- E06 C · PASS · NO_PATH · 요구 충족 False
- E06 B · PASS · NO_PATH · 요구 충족 False
- E07 A · FAIL · NO_PATH · 요구 충족 False
- E07 C · PASS · NO_PATH · 요구 충족 False
- E07 B · PASS · NO_PATH · 요구 충족 False
- E08 A · FAIL · NO_PATH · 요구 충족 False
- E08 C · PASS · NO_PATH · 요구 충족 False
- E08 B · PASS · NO_PATH · 요구 충족 False
- E09 A · FAIL · NO_PATH · 요구 충족 False
- E09 C · PASS · NO_PATH · 요구 충족 False
- E09 B · PASS · NO_PATH · 요구 충족 False
- E10 A · FAIL · NO_PATH · 요구 충족 False
- E10 C · PASS · NO_PATH · 요구 충족 False
- E10 B · PASS · NO_PATH · 요구 충족 False
- N01 A · FAIL · NO_PATH · 요구 충족 False
- N01 C · PASS · NO_PATH · 요구 충족 False
- N01 B · PASS · NO_PATH · 요구 충족 False
- N02 A · FAIL · NO_PATH · 요구 충족 False
- N02 C · PASS · NO_PATH · 요구 충족 False
- N02 B · PASS · NO_PATH · 요구 충족 False
- N03 A · FAIL · NO_PATH · 요구 충족 False
- N03 C · PASS · NO_PATH · 요구 충족 False
- N03 B · PASS · NO_PATH · 요구 충족 False
- N04 A · FAIL · NO_PATH · 요구 충족 False
- N04 C · PASS · NO_PATH · 요구 충족 False
- N04 B · PASS · NO_PATH · 요구 충족 False
- N05 A · FAIL · NO_PATH · 요구 충족 False
- N05 C · PASS · NO_PATH · 요구 충족 False
- N05 B · PASS · NO_PATH · 요구 충족 False
- N06 A · FAIL · NO_PATH · 요구 충족 False
- N06 C · PASS · NO_PATH · 요구 충족 False
- N06 B · PASS · NO_PATH · 요구 충족 False
- N07 A · FAIL · NO_PATH · 요구 충족 False
- N07 C · PASS · NO_PATH · 요구 충족 False
- N07 B · PASS · NO_PATH · 요구 충족 False
- N08 A · FAIL · NO_PATH · 요구 충족 False
- N08 C · PASS · NO_PATH · 요구 충족 False
- N08 B · PASS · NO_PATH · 요구 충족 False
- N09 A · FAIL · NO_PATH · 요구 충족 False
- N09 C · PASS · NO_PATH · 요구 충족 False
- N09 B · PASS · NO_PATH · 요구 충족 False
- N10 A · FAIL · NO_PATH · 요구 충족 False
- N10 C · PASS · NO_PATH · 요구 충족 False
- N10 B · PASS · NO_PATH · 요구 충족 False
- H01 A · FAIL · NO_PATH · 요구 충족 False
- H01 C · PASS · NO_PATH · 요구 충족 False
- H01 B · PASS · NO_PATH · 요구 충족 False
- H02 A · FAIL · NO_PATH · 요구 충족 False
- H02 C · PASS · NO_PATH · 요구 충족 False
- H02 B · PASS · NO_PATH · 요구 충족 False
- H03 A · FAIL · NO_PATH · 요구 충족 False
- H03 C · PASS · NO_PATH · 요구 충족 False
- H03 B · PASS · NO_PATH · 요구 충족 False
- H04 A · FAIL · NO_PATH · 요구 충족 False
- H04 C · PASS · NO_PATH · 요구 충족 False
- H04 B · PASS · NO_PATH · 요구 충족 False
- H05 A · FAIL · NO_PATH · 요구 충족 False
- H05 C · PASS · NO_PATH · 요구 충족 False
- H05 B · PASS · NO_PATH · 요구 충족 False
- H06 A · FAIL · NO_PATH · 요구 충족 False
- H06 C · PASS · NO_PATH · 요구 충족 False
- H06 B · PASS · NO_PATH · 요구 충족 False
- H07 A · FAIL · NO_PATH · 요구 충족 False
- H07 C · PASS · NO_PATH · 요구 충족 False
- H07 B · PASS · NO_PATH · 요구 충족 False
- H08 A · FAIL · NO_PATH · 요구 충족 False
- H08 C · PASS · NO_PATH · 요구 충족 False
- H08 B · PASS · NO_PATH · 요구 충족 False
- H09 A · FAIL · NO_PATH · 요구 충족 False
- H09 C · PASS · NO_PATH · 요구 충족 False
- H09 B · PASS · NO_PATH · 요구 충족 False
- H10 A · FAIL · NO_PATH · 요구 충족 False
- H10 C · PASS · NO_PATH · 요구 충족 False
- H10 B · PASS · NO_PATH · 요구 충족 False
