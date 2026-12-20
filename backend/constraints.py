"""Conservative Korean requirement extraction. No experiment imports or answer keys."""
import re
from math import hypot

from geometry import START, SPEED, RADIUS

TYPES = {"원형":"circle", "원":"circle", "직선":"line", "도넛":"donut",
         "부채꼴":"sector", "추적":"tracking"}
TYPE = re.compile(r"원형|직선|도넛|부채꼴|추적|(?<![가-힣])원(?=[은을과이으의\s,.]|$)")
COORD = re.compile(r"\(\s*(\d+)\s*,\s*(\d+)\s*\)")
NUM = r"(\d+(?:\.\d+)?)\s*(ms|밀리초|초)"
COUNT = {"한":1, "두":2, "세":3, "네":4}
FIELDS = {
    "innerRadius":r"(?:안쪽\s*반경|내반경|innerRadius)",
    "radius":r"(?:바깥\s*반경|반경|반지름|radius)",
    "width":r"(?:폭|너비|width)", "length":r"(?:길이|length)",
    "damage":r"(?:피해량|피해|damage)", "direction":r"(?:방향|direction)", "angle":r"(?:개방각|각도|angle)"
}
EDITABLE = ("x","y","radius","innerRadius","width","startMs","warningMs","durationMs")


def ms(match):
    return round(float(match[1]) * (1000 if match[2]=="초" else 1))


def extract(prompt):
    required, unknown, preferences, flexible = {}, [], [], []
    text = prompt.lower().replace("밀리초", "ms")
    def blank(match):
        return " " * len(match[0])

    # Separate explicitly optional clauses before interpreting numeric values.
    def optional(m):
        (preferences if re.search("선호|가능하면|되도록", m[0]) else flexible).append(m[0].strip())
        return blank(m)
    text = re.sub(r"(?:가능하면|되도록|선호|조정 가능)[^,.\n]*|[^,.\n]*(?:조정 가능|변경 가능|선호)", optional, text)
    if re.search(r"대략|약\s*\d|랜덤|무작위|제외|금지|아닌|또는|중 하나|하지 마|빼고|말고|없이|[~±]|-\d", text):
        unknown.append("모호한 수량, 선택 또는 부정 표현")
    if re.search(r"\d{10,}", text):
        return dict(required={}, adjustable=flexible, preferences=preferences, unknown=["수치 범위 불명확"])
    count = re.search(r"총\s*(\d+)\s*개", text) or re.search(r"(\d+|한|두|세|네)\s*(?:개|번|회)", text)
    if count:
        required["count"] = COUNT.get(count[1], int(count[1]) if count[1].isdigit() else None)
    text = re.sub(r"(?:총\s*)?(?:\d+|한|두|세|네)\s*(?:개|번|회)", blank, text)
    total = re.search(r"(?:전체(?:\s*패턴)?|패턴|총)\s*(?:길이|시간|지속 시간)?(?:는|은|이)?\s*"+NUM, text)
    if total:
        required["totalMs"] = ms(total)
        text = text[:total.start()]+blank(total)+text[total.end():]
    gap = re.search(r"공백(?:은|이)?\s*"+NUM+r"\s*(?:이하|이내)", text)
    if gap:
        required["maxGapMs"] = ms(gap)
        text = text[:gap.start()]+blank(gap)+text[gap.end():]
    split = re.search(r"겹치지|분리|끝난 뒤|차례|순차|순서대로|이어서|직후|다음에", text)
    overlap = re.search(r"겹쳐|겹치게|중첩|동시에|함께 겹", text)
    if overlap and not re.search(r"겹치지", text):
        required["timing"] = "overlap"
        minimum = re.search(r"최소\s*"+NUM, text)
        required["overlapMs"] = ms(minimum) if minimum else 1
        if minimum:
            text = text[:minimum.start()]+blank(minimum)+text[minimum.end():]
    elif split or gap:
        required["timing"] = "sequence"
    if re.search(r"겹치지", text) and re.search(r"동시에|함께 겹", text):
        unknown.append("시간 관계 상충")
    if re.search(r"이상|이하|이내|미만|초과|최대|최소", text):
        unknown.append("지원하지 않는 수치 범위")

    mentions = list(TYPE.finditer(text))
    types = [TYPES[m[0]] for m in mentions]
    n = required.get("count", len(types))
    if not 1 <= n <= 64 or not types:
        return dict(required=required, adjustable=flexible, preferences=preferences,
                    unknown=unknown+["공격 유형 또는 개수 불명확"])
    if len(types)==1 and n>1:
        types *= n
    if len(types)!=n:
        unknown.append("공격별 유형 대응 불명확")
    fields = [dict(type=t) for t in types]
    required["attacks"] = fields
    if len(types)>1:
        required.setdefault("count", len(types))

    def put(index, key, val):
        if key in fields[index] and fields[index][key]!=val:
            unknown.append(f"#{index+1} {key} 중복")
        fields[index][key] = val

    def owner(pos, key):
        if key in ("innerRadius","width","length","angle"):
            allowed = {"innerRadius":"donut","width":"line","length":"line","angle":"sector"}[key]
            ids = [j for j,t in enumerate(types) if t==allowed]
        elif key=="radius":
            ids = [j for j,t in enumerate(types) if t!="line"]
        else:
            ids = list(range(len(types)))
        if not ids:
            unknown.append("유형과 속성 불일치")
            return 0
        if len(ids)==1:
            return ids[0]
        if len(mentions)!=len(types):
            unknown.append(f"{key} 적용 대상 불명확")
            return ids[0]
        # Prefer the only type in the clause, then the closest mention.
        offsets = [m.start() for m in re.finditer(r"[.,\n]|다음에|이어서|(?:과|와)\s", text)]
        def cost(i):
            a,b = sorted((pos,mentions[i].start()))
            return (sum(a < k < b for k in offsets),b-a)
        return min(ids,key=cost)

    coords = list(COORD.finditer(text))
    for i,m in enumerate(coords):
        j = i if len(coords)==len(types) else owner(m.start(),"x")
        put(j,"x",int(m[1]))
        put(j,"y",int(m[2]))
    text = COORD.sub(blank, text)
    if "플레이어 시작점" in text and not coords:
        j = owner(text.index("플레이어 시작점"),"x")
        put(j,"x",START[0])
        put(j,"y",START[1])

    for key, prefix in FIELDS.items():
        pattern = prefix+r"(?:은|는|이|가|을|를)?\s*(\d+)\s*(?:px|도)?"
        items = list(re.finditer(pattern, text, re.I))
        for i,m in enumerate(items):
            j = i if len(items)==len(types) else owner(m.start(),key)
            put(j,key,int(m[1]))
        text = re.sub(pattern, blank, text, flags=re.I)
    for key, prefix in [("durationMs", r"(?:피해\s*)?지속(?:\s*시간)?|durationms"),
                        ("warningMs", r"예고(?:\s*시간)?|warningms"),
                        ("startMs", r"예고\s*시작(?:\s*시간)?|startms"),
                        ("fireMs", r"(?:실제\s*)?발동(?:\s*시간)?|firems")]:
        pat = r"(?:"+prefix+r")(?:은|는|이|을)?\s*"+NUM
        for m in re.finditer(pat,text):
            put(owner(m.start(),key),key,ms(m))
        text = re.sub(pat,blank,text)
    for m in re.finditer(NUM,text):
        following = text[m.end():m.end()+18]
        if re.match(r"\s*(?:에|후|뒤)?\s*(?:실제\s*)?(?:공격\s*)?(?:발동|폭발|터뜨|터지)",following):
            key = "fireMs"
        elif re.match(r"\s*(?:동안\s*)?(?:피해|지속)",following):
            key = "durationMs"
        elif re.match(r"\s*(?:동안\s*)?예고",following):
            key = "warningMs"
        else:
            unknown.append("시간 의미 불명확")
            continue
        put(owner(m.start(),key),key,ms(m))
    if re.search(r"\d",re.sub(NUM,blank,text)):
        unknown.append("해석되지 않은 수치")
    return dict(required=required, adjustable=flexible, preferences=preferences,
                unknown=sorted(set(unknown)))


def check(spec, pattern):
    req = spec["required"]
    errors = []
    attacks = pattern["attacks"]
    fires = [a["startMs"]+a["warningMs"] for a in attacks]
    ends = [fire+a["durationMs"] for fire,a in zip(fires,attacks)]
    def compare(field, expected, actual, attack_id=None):
        if expected!=actual:
            errors.append(dict(field=field,expected=expected,actual=actual,attackId=attack_id))
    if "count" in req:
        compare("count",req["count"],len(attacks))
    if "totalMs" in req:
        compare("totalMs",req["totalMs"],max(ends))
    for i, target in enumerate(req.get("attacks",[])):
        actual = dict(attacks[i],fireMs=fires[i]) if i<len(attacks) else {}
        for key,value in target.items():
            compare(key,value,actual.get(key),i+1)
    if req.get("timing")=="overlap" and min(ends)-max(fires)<req["overlapMs"]:
        compare("minOverlapMs",req["overlapMs"],min(ends)-max(fires))
    if req.get("timing")=="sequence":
        for i,(start,end) in enumerate(zip(fires[1:],ends),2):
            if start < end or start-end > req.get("maxGapMs",float("inf")):
                compare("gapMs",[0,req.get("maxGapMs")],start-end,i)
    return dict(status="UNKNOWN" if spec["unknown"] else "FAIL" if errors else "PASS", violations=errors)


def conflict(spec):
    if spec["unknown"]:
        return None
    for i,a in enumerate(spec["required"].get("attacks",[]),1):
        if a["type"]!="circle" or not {"x","y","radius","fireMs"} <= a.keys():
            continue
        offset = hypot(a["x"]-START[0], a["y"]-START[1])
        bound = offset + SPEED*a["fireMs"]
        if bound <= a["radius"]+RADIUS:
            earliest = int((a["radius"]+RADIUS-offset)/SPEED)+1
            return dict(attackId=i, required=a, maxDistancePx=bound, mustExceedPx=a["radius"]+RADIUS,
                        message=f"#{i} {a['fireMs']}ms 발동 시 중심 거리 상한 {bound:g}px, 무피격에는 {a['radius']+RADIUS}px 초과 필요",
                        alternatives=[f"최소 {earliest}ms 이후로 발동 늦추기 (필요조건)",
                                      "반경을 줄이기", "중심을 시작점에서 멀리 옮기기"],
                        approvalRequired=True)
    return None
