"""Small standalone SVG exports for the measured experiment summaries."""
from html import escape

CHARTS = ["pass", "difficulty", "group", "repairs", "latency", "tokens", "issues", "intent"]
V2_CHARTS = ["requirements", "joint", "candidates", "adoption", "outcomes"]
COLORS = {"A":"#8db8ff", "B":"#ffbb75", "C":"#62e5c9", "D":"#62e5c9"}


def render(path, summary):
    groups = summary["sections"]
    arms = summary["methods"]
    overall = groups["all"]
    source = "MOCK · 규칙 기반 시연" if summary["source"]=="mock" else "OPENAI · " + summary["model"]
    source += "   /   " + summary["run"] + (" · 부분 실행" if not summary["complete"] else "")
    legend = "A 단순 생성     C 검증 피드백" + ("     B 무피드백 재시도" if "B" in arms else "")
    if "D" in arms:
        legend = legend.replace("C 검증 피드백","D 검증 피드백 + 후보 탐색")

    def chart(name, title, bars, unit="", fixed=None):
        height = max(240, 150+len(bars)*34)
        limit = fixed or max([abs(v) for _, _, v in bars if v is not None]+[1])
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 {height}" width="920" height="{height}">',
               '<rect width="100%" height="100%" fill="#101927"/>',
               '<g fill="#eaf3ff" font-family="Malgun Gothic, sans-serif" font-size="16">',
               f'<text x="30" y="34" fill="#62e5c9">{escape(source)}</text>',
               f'<text x="30" y="72" font-size="25" font-weight="bold">{escape(title)}</text>',
               f'<text x="30" y="101" fill="#b3c4db">{legend}</text>']
        if not bars:
            svg.append('<text x="30" y="160">기록된 원인 없음</text>')
        for i, (label, arm, value) in enumerate(bars):
            y = 137+i*34
            color = COLORS[arm]
            n = overall[arm]["n"]
            if name == "latency":
                n = overall[arm]["timingN"]
            elif name == "intent" and label != "명시 요구 충족":
                n = overall[arm]["intentN"]
            elif name == "tokens":
                n = overall[arm]["input_tokens_n" if label=="입력" else "output_tokens_n"]
            elif name=="adoption":
                n = overall[arm]["tested" if label=="후보 통과" else "offered"]
            elif name=="candidates":
                n = overall[arm]["searches"]
            text = "해당 없음" if value is None else f"{round(value,2):g}{unit}"
            suffix = "" if name in ("difficulty","group") else f" (n={n})"
            svg.append(f'<text x="30" y="{y}">{escape(label)} · {arm}{suffix}</text>')
            if value is not None:
                w = 464*abs(value)/limit
                svg.extend([f'<rect x="292" y="{y-13}" width="464" height="13" rx="4" fill="#23334c"/>',
                            f'<rect x="292" y="{y-13}" width="{w}" height="13" rx="4" fill="{color}"/>'])
            svg.append(f'<text x="885" y="{y}" text-anchor="end" fill="{color}">{text}</text>')
        (path/(name+".svg")).write_text("\n".join(svg+["</g></svg>"]), encoding="utf8")

    def fields(pairs):
        return [(label, arm, overall[arm][key]) for label, key in pairs for arm in arms]

    paired = "D" in arms
    if paired:
        chart("pass","회피 검증 통과율 · 생성물 기준",fields([("최초","initialPlayPct"),("최종","finalPlayPct")]),"%",100)
        chart("requirements","독립 정답으로 채점한 명시 요구 충족률",fields([("최초","initialMeetsPct"),("최종","finalMeetsPct")]),"%",100)
        chart("joint","회피와 요구 동시 성공률 · 충돌 및 미판정 제외 없이 집계",
              fields([("최초","initialJointPct"),("최종","jointPct")]),"%",100)
        chart("candidates","탐색 후보 수 · D 탐색 전체",[(label,"D",overall["D"][key]) for label,key in
              [("평가 후보","tested"),("통과 후보","passedCandidates"),("채택 응답","adopted")]])
        chart("adoption","후보 통과율 및 통과 후보를 제시한 응답의 채택률",
              [("후보 통과","D",overall["D"]["candidatePct"]),("모델 채택","D",overall["D"]["adoptionPct"])],"%",100)
        chart("outcomes","방식별 판정 건수",fields([("동시 성공","joint"),("조건 충돌","conflict"),("추출 미확정","extractionUnknown")]))
    else:
        chart("pass", "검증 통과율 · 전체 실행 표본", fields([("최종", "passPct")]), "%", 100)
    for name, title, labels in [
        ("difficulty", "난이도별 통과율", [("쉬움","easy"), ("보통","normal"), ("어려움","hard")]),
        ("group", "요구사항별 통과율", [("일반","general"), ("도전","challenge"), ("추적","tracking")])]:
        chart(name, title.replace("통과율","동시 성공률") if paired else title,
              [(f"{label} {groups[key][a]['n']}건", a, groups[key][a]["jointPct" if paired else "passPct"])
                            for label, key in labels for a in arms if groups[key][a]["n"]], "%", 100)
    chart("repairs", "수정 횟수별 성공 건수", [(f"수정 {i}회", a, overall[a]["jointAt" if paired else "successfulAt"][str(i)])
                                      for i in range(4) for a in arms])
    chart("latency", "패턴당 누적 실행 시간", fields([("평균","meanMs"),("중앙값","medianMs"),("P95","p95Ms")]), " ms")
    chart("tokens", "방식별 토큰 합계 · 사용량이 제공된 실행만", fields([("입력","input_tokens"),("출력","output_tokens")]))
    codes = sorted({code for r in overall.values() for code in r["issues"]},
                   key=lambda c: -sum(r["issues"].get(c,0) for r in overall.values()))
    chart("issues", "실패·미판정 사유 · 실행별 동일 코드 1건", [(code,a,overall[a]["issues"].get(code,0))
                                              for code in codes[:8] for a in arms])
    chart("intent", "최초 대비 보존과 명시 요구 충족 · 변화율 막대는 절댓값",
          fields([("개수 유지","countKeptPct"),("유형 유지","typesKeptPct"),("피해 변화","damagePct"),
                  ("면적 변화","areaPct"),("길이 변화","durationPct"),("명시 요구 충족","meetsPct")]), "%")
