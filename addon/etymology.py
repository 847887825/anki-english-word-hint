"""Etymology & word-family manager with offline morpheme breakdown and SQLite cache.

Sources (fetched on demand and cached locally in user_files/etymology_cache.sqlite):
1. Built-in offline prefix/root/suffix analyzer (zero network, instant)
2. Youdao Dictionary public etymology + related-word (同根词) endpoint
3. English Wiktionary MediaWiki API (CC BY-SA 4.0) fallback for rare/academic words
"""

from __future__ import annotations

import html
import json
import pathlib
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from typing import Any, Callable, Optional

USER_AGENT = "AnkiEnglishWordHint/1.1 (https://github.com/847887825/anki-english-word-hint)"
MISS_CACHE_TTL_SECONDS = 7 * 24 * 3600

# Curated high-frequency English prefixes, roots, and suffixes for 100% offline breakdown.
_PREFIXES: list[tuple[str, str]] = sorted(
    [
        ("counter", "反对/对抗"),
        ("electro", "电"),
        ("extra", "超出/额外"),
        ("hydro", "水"),
        ("hyper", "过度/超级"),
        ("inter", "在…之间/相互"),
        ("intra", "在…内部"),
        ("intro", "向内"),
        ("macro", "宏观/大"),
        ("micro", "微观/小"),
        ("multi", "多"),
        ("neuro", "神经"),
        ("ortho", "正确/直"),
        ("over", "过度/在…之上"),
        ("photo", "光"),
        ("proto", "原始/第一"),
        ("pseudo", "伪/假"),
        ("psych", "心理/精神"),
        ("retro", "向后/追溯"),
        ("super", "超级/在…之上"),
        ("supra", "超越/之上"),
        ("trans", "跨越/转移"),
        ("ultra", "极端/超越"),
        ("under", "在…之下/不足"),
        ("anti", "反对/抗"),
        ("arch", "主要/首领"),
        ("auto", "自动/自身"),
        ("bene", "好/善"),
        ("cent", "百/百分之一"),
        ("circ", "环绕/圆"),
        ("centi", "百分之一"),
        ("contra", "反对/相反"),
        ("cyber", "网络/控制"),
        ("deca", "十"),
        ("demo", "人民"),
        ("fore", "预先/前面"),
        ("hemi", "半"),
        ("homo", "相同"),
        ("kilo", "千"),
        ("meta", "超越/变化"),
        ("milli", "千分之一"),
        ("mini", "微小"),
        ("mono", "单一"),
        ("omni", "全/一切"),
        ("para", "旁边/类似"),
        ("peri", "周围"),
        ("philo", "爱"),
        ("poly", "多"),
        ("post", "在…之后"),
        ("quad", "四"),
        ("semi", "半"),
        ("tele", "远程/远距离"),
        ("thermo", "热"),
        ("vice", "副/代理"),
        ("bio", "生命"),
        ("com", "共同/加强"),
        ("con", "共同/加强"),
        ("col", "共同"),
        ("cor", "共同"),
        ("dis", "否定/分开"),
        ("dys", "不良/困难"),
        ("eco", "生态"),
        ("epi", "在…之上"),
        ("geo", "地球/土地"),
        ("mal", "坏/不良"),
        ("mid", "中间"),
        ("mis", "错误/坏"),
        ("neo", "新"),
        ("non", "非/不"),
        ("out", "超出/向外"),
        ("pan", "全/泛"),
        ("pre", "预先/在…之前"),
        ("pro", "向前/支持"),
        ("sub", "在…之下/次级"),
        ("sup", "在…之下"),
        ("sur", "超过/在…之上"),
        ("sym", "共同/一起"),
        ("syn", "共同/一起"),
        ("tri", "三"),
        ("uni", "单一"),
        ("ab", "离开/偏离"),
        ("ad", "朝向/加强"),
        ("an", "无/不"),
        ("be", "使…/围绕"),
        ("bi", "二/双"),
        ("co", "共同"),
        ("de", "向下/去除/否定"),
        ("di", "二/分开"),
        ("em", "使进入"),
        ("en", "使…/进入"),
        ("ex", "向外/前任"),
        ("il", "不/否定"),
        ("im", "不/向内"),
        ("in", "不/向内"),
        ("ir", "不/否定"),
        ("ob", "反对/朝向"),
        ("per", "贯穿/完全"),
        ("re", "再次/回"),
        ("se", "分开"),
        ("un", "不/相反"),
    ],
    key=lambda kv: -len(kv[0]),
)

_ROOTS: dict[str, str] = {
    "act": "做/行动",
    "ag": "做/推动",
    "alt": "高/改变",
    "am": "爱",
    "anim": "生命/心神",
    "ann": "年",
    "annu": "年",
    "aqu": "水",
    "aqua": "水",
    "arch": "统治/古老",
    "art": "技艺/艺术",
    "ast": "星",
    "astr": "星",
    "aud": "听",
    "audi": "听",
    "aug": "增加",
    "bar": "压力/重",
    "bell": "战争",
    "biblio": "书",
    "bio": "生命",
    "brev": "短",
    "cad": "落下",
    "cap": "抓/头/容纳",
    "capt": "抓/拿",
    "carn": "肉",
    "ced": "走/让步",
    "ceed": "走",
    "cess": "走/让步",
    "cent": "百",
    "centr": "中心",
    "cept": "拿/取",
    "cert": "确定",
    "chron": "时间",
    "cid": "切/杀/落",
    "cis": "切",
    "cit": "唤起/引用",
    "civ": "公民/城市",
    "claim": "呼喊/宣称",
    "clam": "呼喊",
    "clar": "清楚/明亮",
    "clin": "倾斜",
    "clos": "关闭",
    "clud": "关闭",
    "clus": "关闭",
    "cogn": "知道/认识",
    "cord": "心",
    "corp": "身体/团体",
    "cosm": "宇宙/秩序",
    "crac": "统治",
    "crat": "统治者",
    "cre": "生长/创造",
    "creat": "创造",
    "cred": "相信/信用",
    "crit": "判断",
    "cult": "耕种/培养",
    "cur": "跑/关心",
    "curr": "跑/流",
    "curs": "跑",
    "cycl": "圆/环",
    "dem": "人民",
    "demo": "人民",
    "dent": "牙齿",
    "derm": "皮肤",
    "dic": "说",
    "dict": "说/命令",
    "doc": "教",
    "doct": "教",
    "dom": "家/统治",
    "don": "给予",
    "duc": "引导",
    "duct": "引导",
    "dur": "持久/硬",
    "dyn": "力量",
    "dynam": "力量",
    "equ": "相等",
    "equi": "相等",
    "err": "漫游/犯错",
    "fac": "做/制造",
    "fact": "做/事实",
    "fect": "做/制造",
    "fer": "带来/承载",
    "fid": "信任",
    "fig": "塑造",
    "fin": "结束/界限",
    "firm": "坚定",
    "fix": "固定",
    "flect": "弯曲",
    "flex": "弯曲",
    "flor": "花",
    "flu": "流",
    "form": "形状/形成",
    "fort": "强壮",
    "frag": "破碎",
    "fract": "破碎",
    "fug": "逃离",
    "fus": "倾倒/融合",
    "gen": "出生/产生/种族",
    "geo": "地球/土地",
    "gest": "搬运/产生",
    "gnos": "知道",
    "grad": "步/级",
    "gram": "写/图",
    "graph": "写/画/记录",
    "grat": "感激/愉快",
    "grav": "重",
    "greg": "群/聚集",
    "gress": "行走/前进",
    "hab": "拥有/居住",
    "habit": "居住/习惯",
    "her": "黏附/继承",
    "hes": "黏附",
    "hosp": "客人",
    "hum": "土/人",
    "hydr": "水",
    "ident": "相同",
    "ign": "火",
    "imag": "图像",
    "it": "走",
    "jac": "投掷",
    "ject": "投掷/扔",
    "join": "连接",
    "junct": "连接",
    "jur": "法律/发誓",
    "jus": "法律/公正",
    "just": "公正",
    "lab": "劳动",
    "labor": "劳动",
    "lat": "宽/搬运",
    "lav": "洗",
    "lect": "选择/读/收集",
    "leg": "法律/读/委派",
    "lev": "举起/轻",
    "lib": "自由/书",
    "liber": "自由",
    "lig": "绑/连接",
    "limin": "门槛/限制",
    "lin": "线",
    "lingu": "语言",
    "liter": "文字",
    "loc": "地方",
    "log": "言语/学科/推理",
    "loqu": "说话",
    "luc": "光/明亮",
    "lud": "玩/演",
    "lum": "光",
    "lumin": "光",
    "lun": "月亮",
    "lus": "玩",
    "magn": "大",
    "man": "手/停留",
    "manu": "手",
    "mar": "海",
    "mater": "母",
    "matr": "母",
    "max": "最大",
    "mech": "机械",
    "med": "中间/医治",
    "medi": "中间",
    "mem": "记忆",
    "memor": "记忆",
    "ment": "心智",
    "merc": "贸易",
    "merg": "沉没/合并",
    "mers": "沉没",
    "meter": "测量",
    "metr": "测量",
    "migr": "迁移",
    "milit": "士兵",
    "min": "小/突出",
    "mir": "惊奇/看",
    "mis": "送/派",
    "miss": "送/派",
    "mit": "送/派",
    "mob": "移动",
    "mod": "方式/适度",
    "mon": "警告/提醒",
    "morph": "形态",
    "mort": "死亡",
    "mot": "移动",
    "mount": "山/上升",
    "mov": "移动",
    "mut": "变化",
    "nat": "出生/自然",
    "naut": "航行",
    "nav": "船",
    "neg": "否定",
    "noc": "伤害/夜",
    "nom": "名字/法则",
    "nomin": "名字",
    "norm": "规范",
    "not": "知道/标记",
    "nov": "新",
    "numer": "数字",
    "nunci": "报告/宣布",
    "nutri": "滋养",
    "onym": "名字",
    "oper": "工作",
    "opt": "选择/视觉",
    "or": "说/祈求",
    "ord": "顺序",
    "ordin": "顺序",
    "ori": "升起/起源",
    "orn": "装饰",
    "pac": "和平",
    "par": "准备/相等/出现",
    "part": "部分",
    "pass": "通过/感受",
    "pater": "父",
    "path": "感情/痛苦/病",
    "patr": "父/祖国",
    "ped": "脚/儿童",
    "pel": "推动/驱赶",
    "pend": "悬挂/称重/支付",
    "pens": "悬挂/花费/思考",
    "pet": "追求/请求",
    "phil": "爱",
    "phob": "恐惧",
    "phon": "声音",
    "photo": "光",
    "phys": "自然/身体",
    "pict": "画",
    "plac": "使平静/位置",
    "plan": "平/计划",
    "plaud": "鼓掌",
    "ple": "满",
    "plen": "满",
    "plet": "满",
    "plic": "折叠",
    "ply": "折叠",
    "pod": "脚",
    "pol": "城市/政治",
    "polis": "城市",
    "pon": "放置",
    "pop": "人民",
    "popul": "人民",
    "port": "搬运/港口",
    "pos": "放置",
    "posit": "放置",
    "pot": "力量/喝",
    "prehend": "抓住",
    "press": "压",
    "prim": "第一",
    "priv": "私人/剥夺",
    "prob": "测试/证明",
    "proper": "适当/拥有",
    "psych": "心理/灵魂",
    "pub": "公众",
    "pugn": "打斗",
    "puls": "推动/跳动",
    "punct": "点/刺",
    "pur": "纯洁",
    "put": "思考/计算",
    "quer": "询问/寻求",
    "quest": "询问/寻求",
    "quir": "询问/寻求",
    "quis": "询问/寻求",
    "rad": "根/光线",
    "radi": "光线/辐射",
    "radic": "根",
    "rang": "排列",
    "rap": "抓/夺",
    "rat": "计算/理性",
    "rect": "直/正",
    "reg": "统治/规则",
    "rid": "笑",
    "rig": "直/僵硬",
    "rog": "问/要求",
    "rot": "轮/转",
    "rud": "原始/粗糙",
    "rupt": "断裂",
    "sacr": "神圣",
    "sal": "盐/跳/安全",
    "san": "健康",
    "sanct": "神圣",
    "sat": "足够",
    "scend": "攀登",
    "sci": "知道",
    "scop": "看/观察",
    "scope": "观察/范围",
    "scrib": "写",
    "script": "写",
    "sec": "切/跟随",
    "sect": "切/分",
    "sed": "坐",
    "sem": "种子/意义",
    "sen": "老",
    "sens": "感觉",
    "sent": "感觉",
    "sequ": "跟随",
    "ser": "连接/排列",
    "serv": "服务/保持",
    "sess": "坐",
    "sid": "坐",
    "sign": "记号/签字",
    "simil": "相似",
    "simul": "同时/模拟",
    "sist": "站立",
    "soci": "同伴/社会",
    "sol": "太阳/单独/安慰",
    "solv": "松开/解决",
    "solut": "松开/解决",
    "somn": "睡眠",
    "son": "声音",
    "soph": "智慧",
    "sort": "种类",
    "spec": "看/种类",
    "spect": "看",
    "sper": "希望",
    "spher": "球",
    "spic": "看",
    "spir": "呼吸/精神",
    "spond": "承诺",
    "st": "站立",
    "sta": "站立",
    "stant": "站立",
    "stat": "站立/状态",
    "stell": "星",
    "stin": "站立",
    "stitut": "建立",
    "strain": "拉紧",
    "strict": "拉紧",
    "string": "拉紧",
    "stru": "建造",
    "struct": "建造/结构",
    "stud": "学习/热心",
    "suad": "劝说",
    "sum": "拿/总计",
    "sumpt": "拿/花费",
    "surg": "上升",
    "tact": "接触",
    "tag": "接触",
    "tail": "切割",
    "tain": "握住/保持",
    "tang": "接触",
    "techn": "技艺/技术",
    "tect": "遮盖",
    "tele": "远",
    "temp": "时间/调节",
    "tempor": "时间",
    "ten": "握住/保持",
    "tend": "伸展/趋向",
    "tens": "伸展",
    "tent": "伸展/尝试",
    "term": "界限/终点",
    "termin": "界限/终点",
    "terr": "土地/恐惧",
    "test": "见证/测试",
    "text": "编织/文本",
    "the": "神/放",
    "theo": "神",
    "therm": "热",
    "thes": "放置",
    "tin": "握住",
    "tom": "切",
    "ton": "声音/张力",
    "top": "地方",
    "tort": "扭曲",
    "tour": "转/旅行",
    "tox": "毒",
    "tract": "拉/拖",
    "trad": "交付/传递",
    "tribut": "给予/分配",
    "trop": "转向",
    "trud": "推",
    "trus": "推",
    "turb": "搅动/混乱",
    "typ": "印/类型",
    "ultim": "最后",
    "umbr": "阴影",
    "und": "波浪",
    "urb": "城市",
    "us": "使用",
    "ut": "使用",
    "vac": "空",
    "vad": "走",
    "vag": "漫游",
    "val": "价值/强壮",
    "van": "空/前卫",
    "var": "变化",
    "vari": "变化",
    "vas": "走/容器",
    "vel": "盖/帆",
    "ven": "来",
    "vent": "来/风",
    "ver": "真实",
    "verb": "词语",
    "vers": "转",
    "vert": "转",
    "vest": "衣服/授予",
    "vi": "道路",
    "via": "道路",
    "vict": "征服",
    "vid": "看见",
    "vig": "活力",
    "vinc": "征服",
    "vis": "看见",
    "vit": "生命",
    "viv": "活",
    "voc": "声音/呼唤",
    "vok": "呼唤",
    "vol": "意志/飞/卷",
    "volv": "滚/转",
    "volut": "滚/转",
    "vor": "吃",
    "vot": "发誓/投票",
    "vulg": "普通/大众",
    "vulner": "伤害",
    "zo": "动物",
}

_SUFFIXES: list[tuple[str, str]] = sorted(
    [
        ("ization", "名词后缀（…化）"),
        ("isation", "名词后缀（…化）"),
        ("ability", "名词后缀（可…性）"),
        ("ibility", "名词后缀（可…性）"),
        ("ational", "形容词后缀"),
        ("graphy", "写/记录/…学"),
        ("phobia", "恐惧症"),
        ("cracy", "统治/政体"),
        ("meter", "测量仪/计"),
        ("metry", "测量法"),
        ("ology", "…学/学科"),
        ("scope", "观察镜/仪"),
        ("ation", "名词后缀（行为/结果）"),
        ("ition", "名词后缀（行为/结果）"),
        ("ative", "形容词后缀（有…倾向）"),
        ("atory", "场所/形容词后缀"),
        ("ment", "名词后缀（行为/结果）"),
        ("ness", "名词后缀（性质/状态）"),
        ("less", "形容词后缀（无…的）"),
        ("able", "形容词后缀（可…的）"),
        ("ible", "形容词后缀（可…的）"),
        ("ship", "名词后缀（关系/身份）"),
        ("hood", "名词后缀（状态/时期）"),
        ("ward", "方向（向…）"),
        ("wise", "方式/方向"),
        ("like", "像…的"),
        ("tion", "名词后缀（行为/状态）"),
        ("sion", "名词后缀（行为/状态）"),
        ("ance", "名词后缀（性质/状态）"),
        ("ence", "名词后缀（性质/状态）"),
        ("ancy", "名词后缀（性质/状态）"),
        ("ency", "名词后缀（性质/状态）"),
        ("ical", "形容词后缀（…的）"),
        ("ious", "形容词后缀（充满…的）"),
        ("eous", "形容词后缀（…的）"),
        ("logy", "…学/学科"),
        ("crat", "统治者/支持者"),
        ("ful", "形容词后缀（充满…的）"),
        ("ous", "形容词后缀（具有…的）"),
        ("ive", "形容词后缀（有…性质的）"),
        ("ity", "名词后缀（性质/状态）"),
        ("ism", "主义/现象"),
        ("ist", "…者/专家"),
        ("ize", "动词后缀（使…化）"),
        ("ise", "动词后缀（使…化）"),
        ("ify", "动词后缀（使成为）"),
        ("ate", "动词/形容词后缀"),
        ("ary", "形容词/名词后缀"),
        ("ory", "形容词/名词后缀"),
        ("ant", "形容词/人后缀"),
        ("ent", "形容词/人后缀"),
        ("ure", "名词后缀（行为/结果）"),
        ("age", "名词后缀（状态/集合）"),
        ("ing", "动名词/现在分词"),
        ("ine", "形容词/名词后缀"),
        ("ion", "名词后缀（行为/状态）"),
        ("al", "形容词/名词后缀"),
        ("ic", "形容词后缀（…的）"),
        ("fy", "动词后缀（使…）"),
        ("ly", "副词后缀（…地）"),
        ("er", "人/物/比较级"),
        ("or", "人/物"),
        ("ty", "名词后缀（性质）"),
        ("y", "名词/形容词后缀"),
    ],
    key=lambda kv: -len(kv[0]),
)


def analyze_morphemes_offline(word: str) -> list[dict[str, str]]:
    """Return a clean offline prefix + root + suffix breakdown when confident.

    Only returns a breakdown if we identify a genuine known root (or >=2 affixes + valid stem)
    so we avoid noisy false-positive splits on short native words like 'keep' or 'apple'.
    """
    w = re.sub(r"[^a-z]", "", (word or "").strip().lower())
    if len(w) < 5:
        return []

    best: list[dict[str, str]] = []
    best_score = 0

    def try_split(
        prefix_item: Optional[tuple[str, str]],
        rem_after_prefix: str,
    ) -> None:
        nonlocal best, best_score

        # Candidate suffix extractions: (suffix_list, middle_stem)
        suffix_trials: list[tuple[list[tuple[str, str]], str]] = [([], rem_after_prefix)]

        for suf, suf_meaning in _SUFFIXES:
            min_rem = 4 if len(suf) == 1 else 3
            if rem_after_prefix.endswith(suf) and len(rem_after_prefix) - len(suf) >= min_rem:
                mid = rem_after_prefix[: -len(suf)]
                suffix_trials.append(([(suf, suf_meaning)], mid))
                # Optional second suffix (e.g., -ion + -al, -at + -ion)
                for suf2, suf2_meaning in _SUFFIXES:
                    min_rem2 = 4 if len(suf2) == 1 else 3
                    if mid.endswith(suf2) and len(mid) - len(suf2) >= min_rem2:
                        suffix_trials.append(
                            ([(suf2, suf2_meaning), (suf, suf_meaning)], mid[: -len(suf2)])
                        )

        for suf_chain, stem in suffix_trials:
            root_match: Optional[tuple[str, str]] = None
            if stem in _ROOTS:
                root_match = (stem, _ROOTS[stem])
            elif stem.endswith("e") and len(stem) >= 4 and stem[:-1] in _ROOTS:
                root_match = (stem, _ROOTS[stem[:-1]])
            elif stem.endswith("i") and len(stem) >= 4 and stem[:-1] in _ROOTS:
                root_match = (stem[:-1], _ROOTS[stem[:-1]])
            elif (stem + "e") in _ROOTS:
                root_match = (stem + "e", _ROOTS[stem + "e"])
            elif len(stem) >= 4 and stem[-1] == stem[-2] and stem[:-1] in _ROOTS:
                root_match = (stem[:-1], _ROOTS[stem[:-1]])

            if root_match is None:
                continue

            parts: list[dict[str, str]] = []
            score = len(root_match[0]) * 3
            if prefix_item is not None:
                parts.append({"part": f"{prefix_item[0]}-", "kind": "prefix", "meaning": prefix_item[1]})
                score += len(prefix_item[0]) * 2 + 2
            parts.append({"part": root_match[0], "kind": "root", "meaning": root_match[1]})
            for s, sm in suf_chain:
                parts.append({"part": f"-{s}", "kind": "suffix", "meaning": sm})
                score += len(s) * 2 + 2

            # Require at least 2 morphemes (e.g., prefix+root or root+suffix)
            if len(parts) >= 2 and score > best_score:
                best = parts
                best_score = score

    # Try without prefix first
    try_split(None, w)

    # Try with 1 prefix (and optional 2nd prefix like un-re- / in-ter-)
    for pref, pref_meaning in _PREFIXES:
        if w.startswith(pref) and len(w) - len(pref) >= 3:
            rem = w[len(pref) :]
            try_split((pref, pref_meaning), rem)

    return best


def _clean_text(text: str) -> str:
    cleaned = html.unescape(text or "")
    cleaned = cleaned.replace("\u200e", "").replace("\u200f", "")
    cleaned = re.sub(r"\[\d+\]", "", cleaned)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines).strip()


def _fetch_youdao_etymology(word: str, timeout: int = 6) -> Optional[dict[str, Any]]:
    params = urllib.parse.urlencode(
        {
            "q": word,
            "dicts": json.dumps({"count": 99, "dicts": [["etym", "rel_word"]]}, separators=(",", ":")),
        }
    )
    url = f"https://dict.youdao.com/jsonapi?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None

    etyms = (payload.get("etym") or {}).get("etyms") or {}
    zh_items: list[dict[str, str]] = []
    for item in etyms.get("zh") or []:
        val = _clean_text(str(item.get("value", "")))
        if val:
            zh_items.append(
                {
                    "text": val,
                    "source": str(item.get("source", "")).strip() or "有道词源",
                }
            )

    en_items: list[dict[str, str]] = []
    for item in etyms.get("en") or []:
        val = _clean_text(str(item.get("value", "")))
        if val:
            en_items.append(
                {
                    "text": val,
                    "source": str(item.get("source", "")).strip() or "Wiktionary",
                }
            )

    rel_words: list[dict[str, Any]] = []
    rel_block = payload.get("rel_word") or {}
    seen_rel: set[str] = {word.lower()}
    for entry in rel_block.get("rels") or []:
        rel = entry.get("rel") or {}
        pos = str(rel.get("pos", "")).strip()
        words_out = []
        for w_item in rel.get("words") or []:
            w_text = str(w_item.get("word", "")).strip()
            tran = _clean_text(str(w_item.get("tran", "")))
            w_lower = w_text.lower()
            if w_text and w_lower not in seen_rel:
                seen_rel.add(w_lower)
                words_out.append({"word": w_text, "meaning": tran})
        if words_out:
            rel_words.append({"pos": pos, "words": words_out[:6]})

    if not zh_items and not en_items and not rel_words:
        return None

    return {
        "zh": zh_items[:2],
        "en": en_items[:2],
        "relWords": rel_words[:5],
        "stem": str(rel_block.get("stem", "")).strip(),
    }


def _extract_wiktionary_paragraphs(html_fragment: str) -> str:
    # Remove noisy MediaWiki boxes, warnings, citations, and styles before extracting <p>
    cleaned = re.sub(r"<style[^>]*>.*?</style>", "", html_fragment, flags=re.S | re.I)
    cleaned = re.sub(
        r"<div[^>]*class=\"[^\"]*(?:warning|error|maintenance|navbox|etymon-warning|mw-empty-elt)[^\"]*\"[^>]*>.*?</div>",
        "",
        cleaned,
        flags=re.S | re.I,
    )
    cleaned = re.sub(r"<table[^>]*>.*?</table>", "", cleaned, flags=re.S | re.I)
    cleaned = re.sub(r"<sup[^>]*class=\"[^\"]*reference[^\"]*\"[^>]*>.*?</sup>", "", cleaned, flags=re.S | re.I)

    paragraphs: list[str] = []
    for raw_p in re.findall(r"<p[^>]*>(.*?)</p>", cleaned, flags=re.S | re.I):
        text = re.sub(r"<[^>]+>", "", raw_p)
        text = _clean_text(text)
        if not text:
            continue
        # Guard against residual MediaWiki template warning paragraphs
        if text.startswith("Etymology link to ") and "ambiguous" in text:
            continue
        paragraphs.append(text)
        if len(paragraphs) >= 2:
            break
    return "\n".join(paragraphs)


def _fetch_wiktionary_etymology(word: str, timeout: int = 8) -> Optional[dict[str, Any]]:
    page = urllib.parse.quote(word, safe="")
    sec_url = (
        f"https://en.wiktionary.org/w/api.php?action=parse&page={page}"
        "&prop=sections&format=json"
    )
    req = urllib.request.Request(sec_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None

    sections = (data.get("parse") or {}).get("sections") or []
    en_prefix: Optional[str] = None
    etym_index: Optional[str] = None
    for sec in sections:
        level = str(sec.get("level", ""))
        line = str(sec.get("line", "")).strip()
        number = str(sec.get("number", ""))
        if level == "2":
            if line == "English":
                en_prefix = number + "."
            elif en_prefix is not None:
                break
        elif en_prefix and number.startswith(en_prefix) and line.startswith("Etymology"):
            etym_index = str(sec.get("index", ""))
            break

    if not etym_index:
        return None

    body_url = (
        f"https://en.wiktionary.org/w/api.php?action=parse&page={page}"
        f"&section={urllib.parse.quote(etym_index, safe='')}"
        "&prop=text&format=json&disableeditsection=1&disabletoc=1"
    )
    req2 = urllib.request.Request(body_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req2, timeout=timeout) as resp2:
            if resp2.status != 200:
                return None
            html_frag = ((json.loads(resp2.read().decode("utf-8")).get("parse") or {}).get("text") or {}).get("*", "")
    except Exception:
        return None

    text = _extract_wiktionary_paragraphs(html_frag)
    if not text:
        return None
    return {
        "zh": [],
        "en": [{"text": text, "source": "Wiktionary"}],
        "relWords": [],
        "stem": "",
    }


class EtymologyManager:
    """Thread-safe etymology resolver backed by local SQLite cache + offline morpheme analysis."""

    def __init__(self, addon_dir: pathlib.Path) -> None:
        self.addon_dir = pathlib.Path(addon_dir)
        self.user_files = self.addon_dir / "user_files"
        self.db_path = self.user_files / "etymology_cache.sqlite"
        self._lock = threading.RLock()
        self._db_ready = False

    def _connect(self) -> sqlite3.Connection:
        self.user_files.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=5)
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _ensure_db(self) -> None:
        if self._db_ready:
            return
        with self._lock:
            if self._db_ready:
                return
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS etymology_cache (
                            word TEXT PRIMARY KEY,
                            payload TEXT NOT NULL,
                            found INTEGER NOT NULL,
                            updated_at REAL NOT NULL
                        )
                        """
                    )
                self._db_ready = True
            finally:
                conn.close()

    def _normalize_word(self, word: str) -> str:
        return re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", (word or "").strip()).lower()

    def _read_cache(self, key: str) -> Optional[dict[str, Any]]:
        if not self.db_path.exists():
            return None
        with self._lock:
            conn = None
            try:
                self._ensure_db()
                conn = self._connect()
                row = conn.execute(
                    "SELECT payload, found, updated_at FROM etymology_cache WHERE word = ?",
                    (key,),
                ).fetchone()
            except Exception:
                return None
            finally:
                if conn is not None:
                    conn.close()

        if row is None:
            return None
        payload_str, found, updated_at = row
        if not found and (time.time() - float(updated_at)) > MISS_CACHE_TTL_SECONDS:
            return None
        try:
            data = json.loads(payload_str)
            data["cached"] = True
            return data
        except Exception:
            return None

    def _write_cache(self, key: str, data: dict[str, Any], found: bool) -> None:
        to_store = {
            "word": key,
            "zh": data.get("zh") or [],
            "en": data.get("en") or [],
            "relWords": data.get("relWords") or [],
            "stem": data.get("stem") or "",
        }
        with self._lock:
            conn = None
            try:
                self._ensure_db()
                conn = self._connect()
                with conn:
                    conn.execute(
                        """
                        INSERT INTO etymology_cache (word, payload, found, updated_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(word) DO UPDATE SET
                            payload = excluded.payload,
                            found = excluded.found,
                            updated_at = excluded.updated_at
                        """,
                        (key, json.dumps(to_store, ensure_ascii=False), int(found), time.time()),
                    )
            except Exception:
                pass
            finally:
                if conn is not None:
                    conn.close()

    def _attach_morphemes(self, word: str, data: dict[str, Any]) -> dict[str, Any]:
        out = dict(data)
        out["word"] = word
        out["morphemes"] = analyze_morphemes_offline(word)
        out["hasContent"] = bool(
            out.get("zh") or out.get("en") or out.get("relWords") or out.get("morphemes")
        )
        return out

    def get_cached_or_offline(self, word: str) -> tuple[dict[str, Any], bool]:
        """Fast synchronous lookup returning (etymology_payload, needs_online_fetch)."""
        key = self._normalize_word(word)
        if not key:
            return (
                {
                    "word": "",
                    "zh": [],
                    "en": [],
                    "relWords": [],
                    "stem": "",
                    "morphemes": [],
                    "hasContent": False,
                    "cached": False,
                },
                False,
            )

        cached = self._read_cache(key)
        if cached is not None:
            return self._attach_morphemes(key, cached), False

        offline_only = {
            "word": key,
            "zh": [],
            "en": [],
            "relWords": [],
            "stem": "",
            "cached": False,
        }
        return self._attach_morphemes(key, offline_only), True

    def fetch_and_cache(
        self,
        word: str,
        source_mode: str = "online_with_offline_fallback",
    ) -> dict[str, Any]:
        """Resolve full etymology (from cache or online Youdao/Wiktionary) and store in SQLite."""
        key = self._normalize_word(word)
        if not key:
            return self.get_cached_or_offline("")[0]

        cached = self._read_cache(key)
        if cached is not None:
            return self._attach_morphemes(key, cached)

        if source_mode == "offline_only":
            return self.get_cached_or_offline(key)[0]

        fetched = _fetch_youdao_etymology(key)

        # If Youdao returned no etymology text at all, fall back to English Wiktionary
        if fetched is None or (not fetched.get("zh") and not fetched.get("en")):
            wikt = _fetch_wiktionary_etymology(key)
            if wikt is not None:
                if fetched is None:
                    fetched = wikt
                else:
                    fetched["en"] = wikt.get("en") or []

        if fetched is not None:
            has_text = bool(fetched.get("zh") or fetched.get("en") or fetched.get("relWords"))
            self._write_cache(key, fetched, found=has_text)
            fetched["cached"] = False
            return self._attach_morphemes(key, fetched)

        empty = {"word": key, "zh": [], "en": [], "relWords": [], "stem": "", "cached": False}
        self._write_cache(key, empty, found=False)
        return self._attach_morphemes(key, empty)

    def fetch_async(
        self,
        word: str,
        source_mode: str = "online_with_offline_fallback",
        on_done: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        def _worker() -> None:
            result = self.fetch_and_cache(word, source_mode=source_mode)
            if on_done is not None:
                on_done(result)

        threading.Thread(target=_worker, name="ewh-etymology", daemon=True).start()

    def cache_stats(self) -> tuple[int, int]:
        """Return (cached_word_count, db_size_bytes)."""
        if not self.db_path.exists():
            return 0, 0
        count = 0
        size = 0
        with self._lock:
            conn = None
            try:
                self._ensure_db()
                conn = self._connect()
                row = conn.execute(
                    "SELECT COUNT(*) FROM etymology_cache WHERE found = 1"
                ).fetchone()
                count = int(row[0]) if row else 0
            except Exception:
                count = 0
            finally:
                if conn is not None:
                    conn.close()
            try:
                if self.db_path.exists():
                    size = self.db_path.stat().st_size
            except Exception:
                size = 0
        return count, size

    def clear_cache(self) -> int:
        if not self.db_path.exists():
            return 0
        with self._lock:
            conn = None
            try:
                self._ensure_db()
                conn = self._connect()
                row = conn.execute("SELECT COUNT(*) FROM etymology_cache").fetchone()
                removed = int(row[0]) if row else 0
                with conn:
                    conn.execute("DELETE FROM etymology_cache")
                conn.isolation_level = None
                conn.execute("VACUUM")
                return removed
            except Exception:
                return 0
            finally:
                if conn is not None:
                    conn.close()
