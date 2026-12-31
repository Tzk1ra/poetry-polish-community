#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BIPro 最小演示脚本
------------------
流程：输入题目 -> 直接生成五言绝句 -> 格式/押韵体检 -> 遮住某一句让模型重写
      -> 新句得分更高才替换 -> 循环若干轮 -> 输出两版对比。

说明：
1. 论文里的打分器是 GLM-10B 这类“分块生成模型”算 mask 困惑度；这里简化成
   让对话模型自己打 0-10 分，再叠加格式、押韵、重字的硬性扣分。
2. 没配置 API Key 时自动进入“演示模式”，用内置模拟模型跑通全流程。
   想要真实写诗，设置环境变量后运行：
       set BIPRO_API_KEY=你的key
       set BIPRO_MODEL=deepseek-chat
       set BIPRO_BASE_URL=https://api.deepseek.com/v1
   （任何 OpenAI 兼容接口都可以，比如 DeepSeek、通义、Kimi、智谱等）
3. 押韵检查用的是内置“平水韵简表”（约 880 个常用韵脚字），查不到的字
   会如实标注“无法判定”，不会瞎猜。

风格指纹：内置 李白 / 王维 / 陶渊明 / 苏轼 / 李清照 / 豪放 / 婉约 / 边塞 / 禅意
九种风格卡片；写新诗、整首改写、逐句遮改、评委打分时都会带上对应指纹。其他自定义风格名仍按普通提示生效。

用法：
    python bipro_demo.py                    # 默认题目《春夜》，3 轮 × 每句 3 候选
    python bipro_demo.py 秋夜 --rounds 5 --samples 3
    python bipro_demo.py 春夜 --style 李白 --rounds 3 --samples 3
    # 改诗模式：把现成的五言绝句改写成李白风格
    python bipro_demo.py --rewrite "春庭夜色寒，月出照花栏。风起落梅尽，独闻啼鸟残。" --style 李白 --rounds 2 --samples 2
    python bipro_demo.py --rewrite-file 原诗.txt --style 王维 --rounds 2 --samples 2
    python bipro_demo.py 春夜 --mock        # 强制演示模式
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter

# ---------------------------------------------------------------------------
# 1. 平水韵简表（只收常用韵脚字，够演示用）
# ---------------------------------------------------------------------------
_RHYME_GROUPS = {
    "一东": "东同童铜桐中终风枫空公功工红鸿虹丛翁通蓬蒙笼匆雄熊弓宫穷丰隆融",
    "二冬": "冬农宗钟龙松冲容蓉庸封胸浓重从逢峰锋烽恭供凶溶",
    "三江": "江窗邦缸降双腔撞",
    "四支": "支移垂吹奇宜仪皮儿离施知驰池规危夷师姿迟眉悲之芝时诗棋旗辞词期基疑丝司葵医帷思滋持随痴维慈遗肌脂雌披嬉篱兹卑亏骑歧谁私窥欺资饥衰锥姨",
    "五微": "微薇晖辉徽挥围帏违霏菲妃飞非扉肥威祈机几讥稀希衣依归",
    "六鱼": "鱼书居车渠余予誉舆锄疏梳虚徐猪庐驴诸除储如墟",
    "七虞": "虞愚娱无芜巫于衢儒濡须株珠殊愉区驱躯朱趋扶符凫雏敷夫肤枢厨俱驹模蒲胡湖壶狐弧孤辜姑徒途图屠奴呼吾梧吴租卢炉芦苏酥乌枯粗都铺",
    "八齐": "齐黎犁梨妻萋凄堤低题提蹄啼鸡稽兮倪霓西栖犀嘶梯迷泥溪圭闺携",
    "九佳": "佳街鞋牌柴钗差涯阶皆谐骸排乖怀淮埋斋",
    "十灰": "灰恢魁回徊梅枚媒煤雷颓崔催摧堆陪杯醅推开哀埃台苔才材财裁来莱栽灾猜胎孩",
    "十一真": "真因茵辛新薪晨辰臣人仁神亲申伸绅身宾滨邻鳞珍尘陈春津秦频银巾民贫纯唇伦轮匀旬巡均臻姻彬",
    "十二文": "文闻纹云氛分纷芬焚坟群裙君军勤斤筋勋薰熏芸欣芹",
    "十三元": "元原源园猿烦繁樊翻喧暄言轩魂浑温孙门尊存村盆昏",
    "十四寒": "寒韩丹单安难餐滩坛檀弹残干肝竿阑栏澜兰看刊丸桓端酸团官观冠欢宽盘漫",
    "十五删": "删关弯湾还环班斑颁蛮颜奸攀顽山闲艰间潺",
    "一先": "先千天坚肩贤弦烟燕莲怜田年颠牵妍研眠边编悬泉迁仙鲜钱煎然延筵船",
    "二萧": "萧箫挑貂刁凋雕迢条超朝潮嚣樵焦蕉椒饶烧遥姚摇谣瑶韶昭招飙标苗描腰邀桥乔娇妖飘",
    "三肴": "肴巢交郊茅嘲钞包胶苞梢蛟凹敲抛",
    "四豪": "豪毫操刀萄高涛皋陶搔骚滔韬毛",
    "五歌": "歌多罗河戈阿和波科柯陀娥蛾鹅萝荷何过磨螺禾哥娑驼",
    "六麻": "麻花霞家茶华沙车牙蛇瓜斜邪芽嘉瑕纱鸦遮叉奢巴",
    "七阳": "阳杨扬香乡光昌堂章张王房芳长塘妆常凉霜藏场央鸯秧床方浆觞梁良航煌皇黄伤",
    "八庚": "庚更羹盲横英烹平评京惊荆明盟鸣荣莹兵兄卿生甥笙牲鲸迎行衡耕萌宏茎莺樱争筝清情晴精睛晶盈楹赢营婴缨贞成城诚呈程声名",
    "九青": "青经形亭庭廷霆蜓停丁钉馨星腥醒灵龄铃玲伶零听厅汀冥铭瓶屏萍萤",
    "十蒸": "蒸承丞陵凌绫菱冰鹰应绳蝇乘升胜兴征凝称登灯僧增层能朋鹏腾藤恒",
    "十一尤": "尤邮优忧流留榴刘由油游悠攸牛修羞秋周州洲舟酬仇柔俦畴筹稠丘抽瘳遒收鸠搜愁休囚求裘球浮谋牟眸楼娄偷头投钩沟幽",
    "十二侵": "侵寻林霖临针斟沈深淫心琴禽擒钦衾吟今襟金音阴岑琳",
    "十三覃": "覃潭谭南男谙庵含涵函岚蚕探贪耽堪",
    "十四盐": "盐檐廉帘嫌严占谦奁纤签瞻炎添兼尖潜阎镰粘淹甜恬拈",
    "十五咸": "咸缄岩谗衔帆衫杉监凡馋搀",
}

# 字 -> 韵部（车、差等跨部字只取第一次出现的韵部，简表够用）
RHYME = {}
for _group, _chars in _RHYME_GROUPS.items():
    for _ch in _chars:
        RHYME.setdefault(_ch, _group)

# ---------------------------------------------------------------------------
# 1.5 风格指纹：只靠“李白”两个字太空泛，换成可执行的风格特征卡片
# ---------------------------------------------------------------------------
STYLE_PROFILES = {
    "李白": {
        "imagery": "明月、酒、长剑、长风、青山、大江、鹏鸟、白云、长安",
        "tone": "豪放、飘逸、洒脱、昂扬，也带孤独与苍茫",
        "markers": "长风、万里、青天、举杯、白云、青山、长安、长啸",
        "syntax": "想象夸张、时空开阔、句式跳脱有气势，情绪直率，以壮阔之景衬豪情",
        "avoid": "堆砌宫廷辞藻，写成婉约闺怨或平淡白描",
    },
    "王维": {
        "imagery": "空山、明月、松间、清泉、竹、浣女、春芳、夕照、青苔",
        "tone": "清幽、淡远、空灵、宁静",
        "markers": "空山、明月、清泉、松间、无人、但闻、复照、芳菲",
        "syntax": "以景写静，少用情绪词，靠色彩、光影和声音作画，白描清简、动词克制",
        "avoid": "直白抒情、堆砌典故、喧闹豪迈的腔调",
    },
    "陶渊明": {
        "imagery": "南山、东篱、菊、桑麻、飞鸟、炊烟、田园、村舍、壶觞",
        "tone": "平淡、自然、真淳、安适，带归隐自得",
        "markers": "悠然、采菊、南山、归鸟、桑麻、田园、复得、尘杂",
        "syntax": "白描口语、少奇字少典故，句法松缓，像自言自语，平淡中有真意",
        "avoid": "辞藻华丽、用典繁密、夸张叫嚣",
    },
    "苏轼": {
        "imagery": "明月、清风、大江、扁舟、赤壁、烟雨、琼楼、青山",
        "tone": "旷达、豪放、豁达、随缘，带人生感慨",
        "markers": "何妨、任、一蓑、千里、人间、如梦、且、谁怕",
        "syntax": "写景后自然转入议论或哲理，转换旷达不粘滞，气势开阔而语气从容",
        "avoid": "拘谨雕琢、一味哀怨、堆砌生僻典故",
    },
    "李清照": {
        "imagery": "残酒、黄花、帘、西风、梧桐、细雨、雁、舴艋舟、双溪",
        "tone": "婉约、清愁、感伤、怀旧，细腻敏感",
        "markers": "愁、瘦、依旧、知否、莫道、怎生、寻、醉",
        "syntax": "以日常细节和口语入诗，叠字与轻声问句多，情从物象细节中透出",
        "avoid": "空泛豪言、生硬用典、直喊口号",
    },
    "豪放": {
        "imagery": "大江、长风、铁马、金戈、关河、千骑、高台、塞云",
        "tone": "豪迈、雄浑、悲壮、慷慨",
        "markers": "万里、千古、凭高、莫问、谁共、长啸、拍栏、纵横",
        "syntax": "大声镗鞳，时空开阔，动词有力，气势直下，偶有悲慨收束",
        "avoid": "纤巧闺阁、堆砌脂粉、气格柔弱",
    },
    "婉约": {
        "imagery": "杨柳、晓风、残月、细雨、画楼、罗幕、落花、孤灯",
        "tone": "含蓄、缠绵、忧伤、低回",
        "markers": "无言、独倚、几许、脉脉、烟柳、残、寂、轻",
        "syntax": "细腻含蓄，以景结情，少直白抒情，重氛围与余味",
        "avoid": "豪言壮语、粗硬直白、堆砌武功意象",
    },
    "边塞": {
        "imagery": "大漠、孤烟、长河、落日、玉门、羌笛、铁衣、胡天、黄沙",
        "tone": "雄浑、苍凉、豪情与思乡交织",
        "markers": "大漠、黄沙、玉门、羌笛、百战、不破、孤城、铁衣",
        "syntax": "景象开阔、色彩浓烈，苦寒与豪情并置，常以边地风物起兴",
        "avoid": "江南庭院、脂粉闺情、轻软细腻的调子",
    },
    "禅意": {
        "imagery": "山寺、钟声、苔径、白云、松风、流水、明月、禅床",
        "tone": "空寂、澄明、超然、安静",
        "markers": "无心、自在、空、寂、闲、忘、清、静",
        "syntax": "简淡含蓄，以眼前景喻理，不直接说教，留白多，句子干净",
        "avoid": "尘世喧嚣、直白说教、堆砌华丽辞藻",
    },
}


def get_style_profile(style):
    return STYLE_PROFILES.get((style or "").strip())


def style_fingerprint_block(style):
    fp = get_style_profile(style)
    if not fp:
        return ""
    return (
        f"【「{style}」风格指纹】\n"
        f"- 常用意象：{fp['imagery']}\n"
        f"- 情感基调：{fp['tone']}\n"
        f"- 标志用词：{fp['markers']}\n"
        f"- 句法气象：{fp['syntax']}\n"
        f"- 避免：{fp['avoid']}\n"
        "请把这些特征化进诗句里，不要只堆砌几个标志词。\n"
    )


def style_prompt_text(style):
    if not style:
        return ""
    return (
        f"风格要求：整体模仿「{style}」的风格，从意象选择、用词习惯、句式节奏和情绪气象上学习；"
        "但不得照搬、改写或拼接该诗人/该风格的现成诗句。\n"
        + style_fingerprint_block(style)
    )


# ---------------------------------------------------------------------------
# 2. 文本清理与体检
# ---------------------------------------------------------------------------
def parse_poem(text):
    """把模型输出清理成若干句纯汉字。"""
    text = re.sub(r"《[^》]*》", "", text)  # 去掉可能带上的标题《……》
    chunks = []
    for raw in text.splitlines():
        s = re.sub(r"[^\u4e00-\u9fff]", "", raw)
        if not s:
            continue
        # 一行里挤了多句（如“春风吹绿柳，夜雨润花丛。”）时按每 5 字切开
        if len(s) > 5 and len(s) % 5 == 0:
            chunks.extend(s[i:i + 5] for i in range(0, len(s), 5))
        else:
            chunks.append(s)
    # 优先保留五字句，过滤掉标题、说明等杂行
    five = [s for s in chunks if len(s) == 5]
    if len(five) >= 4:
        return five[:4]
    return chunks[:4]


def clean_single_line(text):
    """只取一句里的汉字，用于重写后的候选句。"""
    return re.sub(r"[^\u4e00-\u9fff]", "", text)


def check_format(lines):
    issues = []
    if len(lines) != 4:
        issues.append(f"句数为 {len(lines)}，应为 4 句")
    for i, line in enumerate(lines):
        if len(line) != 5:
            issues.append(f"第 {i + 1} 句是 {len(line)} 字，应为 5 字")
    counter = Counter("".join(lines))
    repeats = {ch: n for ch, n in counter.items() if n > 1}
    return {"ok": not issues, "issues": issues, "repeats": repeats}


def rhyme_check(lines):
    if len(lines) < 4 or not lines[1] or not lines[3]:
        return {"status": "invalid", "detail": "句子不完整，无法检查押韵"}
    a, b = lines[1][-1], lines[3][-1]
    ga, gb = RHYME.get(a), RHYME.get(b)
    if ga is None or gb is None:
        unknown = [f"「{c}」" for c, g in ((a, ga), (b, gb)) if g is None]
        return {"status": "unknown", "a": a, "b": b, "ga": ga, "gb": gb,
                "detail": f"韵脚字 {'、'.join(unknown)} 不在内置简表内，无法判定"}
    if ga == gb:
        return {"status": "ok", "a": a, "b": b, "ga": ga, "gb": gb,
                "detail": f"第 2 句「{a}」与第 4 句「{b}」同属「{ga}」"}
    return {"status": "mismatch", "a": a, "b": b, "ga": ga, "gb": gb,
            "detail": f"第 2 句「{a}」属「{ga}」，第 4 句「{b}」属「{gb}」，出韵"}


# ---------------------------------------------------------------------------
# 3. 两种模型：真实 API / 演示用模拟模型
# ---------------------------------------------------------------------------
class RealLLM:
    def __init__(self, base_url, api_key, model):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def chat(self, prompt, temperature=0.8):
        payload = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "stream": False,
        }).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
            },
            method="POST",
        )
        self.calls += 1
        with urllib.request.urlopen(request, timeout=180) as response:
            data = json.loads(response.read().decode("utf-8"))
        usage = data.get("usage") or {}
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)
        return data["choices"][0]["message"]["content"].strip()

    def write_poem(self, title, style=""):
        style_line = style_prompt_text(style)
        prompt = (
            f"你是一位擅长格律诗的诗人。请以《{title}》为题写一首五言绝句。\n"
            + style_line
            + "要求：共四句，每句五个汉字；第二、四句押平水韵同一韵部；"
            "尽量避免重复用字；不要标题、标点和任何解释，每句一行。"
        )
        return self.chat(prompt, temperature=0.9)

    def rewrite_poem(self, original_lines, style, sample=0):
        """把一首现成的五言绝句整体改写成指定风格。"""
        original = "\n".join(original_lines)
        angles = [
            "尽量保留原诗的意象和情感，只把用词、句式和气象换成目标风格",
            "保持原诗主题不变，重组四句的起承转合与画面顺序",
            "保留原诗的情感方向，把部分意象替换成目标风格常用的意象",
        ]
        angle = angles[(sample - 1) % len(angles)]
        prompt = (
            f"你是一位擅长格律诗的诗人。请把下面这首五言绝句改写为「{style}」风格。\n"
            f"原诗：\n{original}\n"
            f"改写方向：{angle}。\n"
            "要求：\n"
            "1. 仍是五言绝句：共四句，每句五个汉字；第二、四句押平水韵同一韵部；"
            "尽量避免重复用字，尽量符合五言绝句平仄。\n"
            "2. 必须保留原诗的主题、主要情感方向，不能改写成无关的另一首诗。\n"
            f"3. 要像「{style}」的风格：从意象、用词、句式节奏和气象上学习，"
            "但不得照搬、改写或拼接该诗人/该风格的现成名句，也不得原样照抄原诗。\n"
            + style_fingerprint_block(style)
            + "4. 不要标题、不要标点、不要任何解释，每句一行，只输出四句诗。"
        )
        return self.chat(prompt, temperature=0.95)

    def rewrite_line(self, title, lines, idx, sample=0, style="", reference=""):
        shown = []
        for i in range(4):
            content = "□□□□□" if i == idx else lines[i]
            shown.append(f"第{i + 1}句：{content}")

        # 把另一句的韵脚和同部常用字告诉模型：要求它改第 2/4 句时按平水韵押韵
        hint = ""
        if idx in (1, 3):
            other = lines[3] if idx == 1 else lines[1]
            ch = other[-1]
            group = RHYME.get(ch)
            if group:
                common = "、".join(_RHYME_GROUPS[group][:36])
                hint = (
                    f"另一韵脚是「{ch}」，属平水韵「{group}」部，新句的末字必须是同部字。"
                    f"「{group}」部常用字：{common}。"
                )
        elif idx == 0:
            hint = "第 1 句可押可不押；如果押韵，末字也要与第 2、4 句同属平水韵一个韵部。"

        # 给不同候选不同的改写方向，避免模型每次都还原成原句
        angles = [
            "更凝练古雅，换掉一个动词或形容词",
            "更含蓄，改用景物细节来暗示情绪",
            "保留画面但换一个意象，如换一种花木、天气或光线",
            "顺序或句式稍作调整，使语气更自然",
            "增强画面里的动静对比，如以声衬静",
        ]
        angle = angles[(sample - 1) % len(angles)]
        original = lines[idx]

        style_line = ""
        if style:
            style_line = (
                f"全诗要延续「{style}」的风格：改写后的这一句在气象、意象和用词上都要与它一致，"
                "但不能照搬或改写该风格的现成诗句。\n"
                + style_fingerprint_block(style)
            )
        reference_line = ""
        if reference:
            reference_line = (
                "原诗是：" + "，".join(reference) + "。"
                "这一句仍要围绕原诗的主题和情感来写，不要偏离。"
            )
        title_part = f"以《{title}》为题的五言绝句" if title else "五言绝句"
        prompt = (
            f"下面是一首{title_part}，请重写第 {idx + 1} 句（用 □ 遮住的那句）。\n"
            + "\n".join(shown)
            + f"\n被遮住的原句是「{original}」。要求：写出与原句不同的新句，"
              "不得原样照抄原句，也不要只换同义字；"
              "只写这一句，五个汉字；保留原意但更贴合题目；"
              "不要与诗里已有的字重复；尽量符合五言绝句平仄；"
            + f"改写方向：{angle}。"
            + style_line
            + reference_line
            + hint
            + "\n不要标点、不要解释，只输出五个字。"
        )
        return self.chat(prompt, temperature=1.0)

    def judge(self, title, lines, style="", reference=""):
        poem = "\n".join(lines)
        style_line = ""
        if style:
            fp = get_style_profile(style)
            style_line = (
                f"本诗指定了风格「{style}」，请再重点看它是否像「{style}」的风格（占一定权重，但不要求复制成句）。\n"
            )
            if fp:
                style_line += (
                    f"风格指纹参考：常用意象 {fp['imagery']}；情感基调 {fp['tone']}；"
                    f"句法气象 {fp['syntax']}。请对照判断，但不要因为堆砌标志词就给高分。\n"
                )
        ref_line = ""
        if reference:
            ref_line = (
                "这是一首改写作品，原诗是：\n"
                + "\n".join(reference)
                + "\n请同时判断改写后是否保留了原诗的主题、主要意象和情感方向；"
                "如果改成了无关的另一首诗，要明显扣分。不要因为字面与原诗不同而扣分。\n"
            )
        title_part = f"以《{title}》为题的五言绝句" if title else "五言绝句"
        prompt = (
            f"你是诗词评审。请给下面这首{title_part}打分（0 到 10 分），"
            "综合考虑：是否切题、意境与画面感、语言是否自然、押韵与节奏。\n"
            + ref_line
            + style_line
            + f"{poem}\n"
            '只输出 JSON，格式：{"score": 数字, "reason": "不超过 20 字的理由"}'
        )
        text = self.chat(prompt, temperature=0.0)
        match = re.search(r'"?score"?\s*[:：]\s*([0-9]+(?:\.[0-9]+)?)', text)
        if not match:
            match = re.search(r"([0-9]+(?:\.[0-9]+)?)", text)
        score = float(match.group(1)) if match else 5.0
        return max(0.0, min(10.0, score))


class MockLLM:
    """演示模式：不联网，按模板返回诗句，并故意留下一个出韵的末句。"""

    TEMPLATES = [
        (("春", "夜", "月", "花", "柳", "雨"), {
            "direct": ["春风吹绿柳", "夜雨润花丛", "静坐闻啼鸟", "推窗看月升"],
            "fixed": ["春风吹绿柳", "夜雨润花丛", "静坐闻啼鸟", "推窗见晓红"],
        }),
        (("秋", "霜", "叶", "雁", "思", "乡"), {
            "direct": ["秋风起白云", "落叶满前村", "独坐思乡客", "寒灯照夜明"],
            "fixed": ["秋风起白云", "落叶满前村", "独坐思乡客", "寒灯照晚昏"],
        }),
    ]
    DEFAULT = {
        "direct": ["青山横远黛", "碧水绕孤城", "日暮行人少", "疏林起暮烟"],
        "fixed": ["青山横远黛", "碧水绕孤城", "日暮行人少", "疏林起晚声"],
    }

    def __init__(self):
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self._tpl = self.DEFAULT

    def _pick(self, title):
        for keywords, template in self.TEMPLATES:
            if any(k in title for k in keywords):
                return template
        return self.DEFAULT

    def write_poem(self, title, style=""):
        self.calls += 1
        self._tpl = self._pick(title)
        return "\n".join(self._tpl["direct"])

    def rewrite_poem(self, original_lines, style, sample=0):
        """演示模式：返回固定的改写样例，仅用于走通流程。"""
        self.calls += 1
        return "\n".join(["春江送客行", "夜月照孤城", "举杯邀白鹭", "长啸入云声"])

    def rewrite_line(self, title, lines, idx, sample=0, style="", reference=""):
        self.calls += 1
        return self._pick(title)["fixed"][idx]

    def judge(self, title, lines, style="", reference=""):
        self.calls += 1
        score = 6.8
        if rhyme_check(lines)["status"] == "ok":
            score += 0.9
        elif rhyme_check(lines)["status"] == "mismatch":
            score -= 1.2
        repeats = check_format(lines)["repeats"]
        score -= 0.5 * len(repeats)
        return round(score, 2)


# ---------------------------------------------------------------------------
# 4. 打分：模型质检分 + 规则硬扣分
# ---------------------------------------------------------------------------
def evaluate(llm, title, lines, style="", reference=None):
    fmt = check_format(lines)
    ry = rhyme_check(lines)
    judge_score = llm.judge(title, lines, style, reference or [])
    penalty = 0.0
    notes = []
    if not fmt["ok"]:
        penalty -= 5.0
        notes.append("格式不合规扣 5 分")
    if ry["status"] == "mismatch":
        penalty -= 1.5
        notes.append("出韵扣 1.5 分")
    elif ry["status"] == "unknown":
        penalty -= 0.3
        notes.append("韵脚无法判定扣 0.3 分")
    if fmt["repeats"]:
        penalty -= 0.3 * len(fmt["repeats"])
        notes.append(f"重字 {len(fmt['repeats'])} 个，每个扣 0.3 分")
    return {
        "judge": round(judge_score, 2),
        "penalty": round(penalty, 2),
        "total": round(judge_score + penalty, 2),
        "fmt": fmt,
        "rhyme": ry,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# 5. BIPro 的 revise 循环（这里只实现“逐句遮住重写”）
# ---------------------------------------------------------------------------
def revise(llm, title, lines, rounds, samples=1, style="", reference=None):
    """逐句遮住重写；每句可采样多个候选，只有综合分严格变高才替换。"""
    current = list(lines)
    current_eval = evaluate(llm, title, current, style, reference)
    trace = []

    for round_no in range(1, rounds + 1):
        changed = False
        for idx in range(4):
            seen = set()
            for sample_no in range(1, samples + 1):
                candidate_line = clean_single_line(
                    llm.rewrite_line(title, current, idx, sample_no, style, reference or [])
                )
                base = {"round": round_no, "idx": idx, "sample": sample_no,
                        "old": current[idx], "new": candidate_line}

                if len(candidate_line) != 5:
                    trace.append({**base, "accepted": False,
                                  "reason": f"返回的不是 5 个字（{len(candidate_line)} 字），丢弃"})
                    continue
                if candidate_line == current[idx]:
                    trace.append({**base, "accepted": False, "reason": "与原句相同"})
                    continue
                if candidate_line in seen:
                    trace.append({**base, "accepted": False, "reason": "与前面采样的候选重复"})
                    continue
                seen.add(candidate_line)

                candidate = list(current)
                candidate[idx] = candidate_line
                candidate_eval = evaluate(llm, title, candidate, style, reference)
                accepted = candidate_eval["total"] > current_eval["total"]

                # 把被拒绝的具体原因说清楚：格式、出韵、重字，还是单纯分数没涨
                why = []
                if not candidate_eval["fmt"]["ok"]:
                    why.extend(candidate_eval["fmt"]["issues"])
                if candidate_eval["rhyme"]["status"] == "mismatch":
                    why.append("出韵（" + candidate_eval["rhyme"]["detail"] + "）")
                elif candidate_eval["rhyme"]["status"] == "unknown":
                    why.append("韵脚无法判定")
                if candidate_eval["fmt"]["repeats"]:
                    why.append("重字：" + "、".join(candidate_eval["fmt"]["repeats"]))
                if accepted:
                    reason = "得分更高，替换"
                elif candidate_eval["total"] == current_eval["total"]:
                    reason = "分数持平，保守保留原句"
                else:
                    diff = candidate_eval["total"] - current_eval["total"]
                    reason = f"综合分低 {abs(diff):.2f}，保留原句"
                if why:
                    reason += "；问题：" + "；".join(why)

                trace.append({**base, "accepted": accepted, "reason": reason,
                              "old_total": current_eval["total"],
                              "new_total": candidate_eval["total"],
                              "new_eval": candidate_eval})
                if accepted:
                    current = candidate
                    current_eval = candidate_eval
                    changed = True
        if not changed:
            break
    return current, current_eval, trace


# ---------------------------------------------------------------------------
# 6. 打印
# ---------------------------------------------------------------------------
def pwidth(text):
    return sum(2 if ord(ch) > 127 else 1 for ch in text)


def pad(text, width):
    return text + " " * max(0, width - pwidth(text))


def print_poem(lines, indent="    "):
    for i, line in enumerate(lines, 1):
        print(f"{indent}{i}. {line}")


def print_report(ev, indent="  "):
    fmt = ev["fmt"]
    ry = ev["rhyme"]
    print(f"{indent}格式：{'通过' if fmt['ok'] else '不通过'}（{len(fmt['issues'])} 处问题）")
    for issue in fmt["issues"]:
        print(f"{indent}  - {issue}")
    if fmt["repeats"]:
        detail = "、".join(f"「{c}」×{n}" for c, n in fmt["repeats"].items())
        print(f"{indent}重字：{detail}")
    status_word = {"ok": "通过", "mismatch": "不通过", "unknown": "无法判定", "invalid": "无法检查"}
    print(f"{indent}押韵：{status_word.get(ry['status'], ry['status'])}，{ry['detail']}")
    print(f"{indent}评分：综合 {ev['total']:.2f}（模型质检 {ev['judge']:.2f}，规则扣分 {ev['penalty']:+.2f}）")
    for note in ev["notes"]:
        print(f"{indent}  - {note}")


def print_basic_check(lines, indent="  "):
    """只做格式、押韵、重字体检，不调用模型打分（适合看原诗）。"""
    fmt = check_format(lines)
    ry = rhyme_check(lines)
    print(f"{indent}格式：{'通过' if fmt['ok'] else '不通过'}（{len(fmt['issues'])} 处问题）")
    for issue in fmt["issues"]:
        print(f"{indent}  - {issue}")
    if fmt["repeats"]:
        detail = "、".join(f"「{c}」×{n}" for c, n in fmt["repeats"].items())
        print(f"{indent}重字：{detail}")
    status_word = {"ok": "通过", "mismatch": "不通过", "unknown": "无法判定", "invalid": "无法检查"}
    print(f"{indent}押韵：{status_word.get(ry['status'], ry['status'])}，{ry['detail']}")
    return fmt, ry


def count_same_lines(original, final):
    return sum(1 for a, b in zip(original, final) if a == b)


def run_rewrite_mode(args, llm, mode):
    """改诗模式：把一首现成的五言绝句改写成指定风格。"""
    if not args.style:
        print("[错误] 改诗模式必须用 --style 指定目标风格，例如 --style 李白。")
        sys.exit(2)

    if args.rewrite_file:
        if args.rewrite:
            print("[错误] --rewrite 和 --rewrite-file 只能二选一。")
            sys.exit(2)
        try:
            with open(args.rewrite_file, "r", encoding="utf-8-sig") as fh:
                raw_original = fh.read()
        except OSError as exc:
            print(f"[错误] 读取原诗文件失败：{exc}")
            sys.exit(2)
    else:
        raw_original = args.rewrite

    original = parse_poem(raw_original)
    if len(original) != 4 or any(len(line) != 5 for line in original):
        print("[错误] 改诗模式目前只支持五言绝句（四句，每句五字）。")
        print(f"       读到的是：{original if original else '空'}")
        sys.exit(2)

    title = args.poem_title or ""
    print("=" * 64)
    print("BIPro 改诗模式：把现成的五言绝句改写成指定风格")
    print(f"模式：{mode}")
    print(f"目标风格：「{args.style}」    重写轮数上限：{args.rounds}    每句每轮候选数：{args.samples}")
    print("=" * 64)

    print("\n【0】原诗")
    print_poem(original)
    print_basic_check(original)
    if isinstance(llm, MockLLM):
        print("  提示：演示模式下改写结果是固定的样例，不代表对原诗的真实改写。")

    # 第一步：整首改写成目标风格的初稿
    print(f"\n【1】整首改写（采样 {args.samples} 个初稿候选）")
    candidates = []
    seen = set()
    try:
        for sample_no in range(1, args.samples + 1):
            raw = llm.rewrite_poem(original, args.style, sample_no)
            lines = parse_poem(raw)
            prefix = f"  候选{sample_no}："
            if len(lines) != 4 or any(len(line) != 5 for line in lines):
                print(f"{prefix}✗ 放弃（返回的不是 4 句 × 5 字，读到 {len(lines)} 句）")
                continue
            if lines == original:
                print(f"{prefix}✗ 放弃（与原诗完全相同，没有改写）")
                continue
            key = "/".join(lines)
            if key in seen:
                print(f"{prefix}✗ 放弃（与前面候选重复）")
                continue
            seen.add(key)
            ev = evaluate(llm, title, lines, args.style, original)
            candidates.append((lines, ev))
            same = count_same_lines(original, lines)
            print(f"{prefix}综合 {ev['total']:.2f}（质检 {ev['judge']:.2f}，规则 {ev['penalty']:+.2f}）；"
                  f"与原诗相同的整句 {same} / 4")
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, TimeoutError) as exc:
        print(f"\n[错误] 调用模型失败：{exc}")
        print("请检查 BIPRO_API_KEY、BIPRO_BASE_URL、BIPRO_MODEL 是否正确，或加 --mock 用演示模式。")
        sys.exit(1)

    if not candidates:
        print("\n没有得到可用的改写初稿，请换模型或重试。")
        sys.exit(1)

    # 取评分最高的初稿
    best_lines, best_eval = max(candidates, key=lambda item: item[1]["total"])
    best_idx = next(i for i, item in enumerate(candidates, 1) if item[0] is best_lines)
    print(f"\n  选为初稿（候选{best_idx}）：")
    print_poem(best_lines, indent="    ")
    print_report(best_eval, indent="  ")

    # 第二步：在改写稿上继续遮句打磨
    print(f"\n【2】遮句打磨（revise，最多 {args.rounds} 轮，每句每轮 {args.samples} 个候选）")
    final_lines, final_eval, trace = revise(
        llm, title, best_lines, args.rounds, args.samples, args.style, original
    )
    if not trace:
        print("  没有尝试任何重写。")
    for item in trace:
        flag = "✓ 采纳" if item["accepted"] else "✗ 放弃"
        if "old_total" in item:
            score_text = f"综合 {item['old_total']:.2f} -> {item['new_total']:.2f}；{item['reason']}"
        else:
            score_text = item["reason"]
        print(f"  [第{item['round']}轮 第{item['idx'] + 1}句 候选{item['sample']}] "
              f"「{item['old']}」->「{item['new']}」 {flag}  ({score_text})")

    # 第三步：原诗与改写对比
    print("\n【3】原诗  vs  " + args.style + "风格改写")
    print(f"  {pad('原诗', 14)}{pad('改写', 14)}")
    print(f"  {'-' * 10}    {'-' * 10}")
    for i in range(4):
        print(f"  {pad(original[i], 14)}{pad(final_lines[i], 14)}")
    print()
    print("  改写稿体检：")
    print_report(final_eval, indent="  ")

    same_original = count_same_lines(original, final_lines)
    same_chars = sum(1 for a, b in zip("".join(original), "".join(final_lines)) if a == b)
    print("\n【4】总结")
    print(f"  综合分：{final_eval['total']:.2f}（这是“风格贴合 + 保留原意 + 诗作质量”的模型质检分，"
          "不能直接和原诗比高低）")
    print(f"  与原诗相同的整句：{same_original} / 4；逐字相同率（按位置）：{same_chars}/20")
    if same_original > 0:
        print("  提示：仍有整句没改，可以加大 --rounds 或换 --samples 再跑。")
    print("  提醒：像不像目标风格由同一个模型自评，只能当参考；出韵、重字已按规则硬性拦截。")
    if isinstance(llm, RealLLM):
        print(f"  调用次数：{llm.calls}，累计 token：输入 {llm.prompt_tokens} / 输出 {llm.completion_tokens}")
    else:
        print(f"  模拟调用次数：{llm.calls}（演示模式不消耗真实 token）")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        description="BIPro 最小演示：直接生成 vs 遮句重写，也可把现成绝句改写成指定风格"
    )
    parser.add_argument("title", nargs="?", default="春夜", help="生成模式的题目，默认：春夜（改诗模式不使用）")
    parser.add_argument("--rounds", type=int, default=3, help="最多重写几轮，默认 3")
    parser.add_argument("--samples", type=int, default=3, help="每句每次重写采样几个候选，默认 3")
    parser.add_argument("--style", default="", help="风格，如 李白、王维、豪放、婉约；改诗模式必填")
    parser.add_argument("--rewrite", default="", help='改诗模式：直接传入原诗，如 "春庭夜色寒，月出照花栏。风起落梅尽，独闻啼鸟残。"')
    parser.add_argument("--rewrite-file", default="", help="改诗模式：从文本文件读取原诗")
    parser.add_argument("--poem-title", default="", help="改诗模式：原诗的题目（可不填）")
    parser.add_argument("--mock", action="store_true", help="强制使用演示模式")
    args = parser.parse_args()

    api_key = os.environ.get("BIPRO_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    base_url = (os.environ.get("BIPRO_BASE_URL")
                or os.environ.get("OPENAI_BASE_URL")
                or "https://api.deepseek.com/v1")
    model_name = os.environ.get("BIPRO_MODEL", "deepseek-chat")

    if args.mock or not api_key:
        llm = MockLLM()
        mode = "演示模式（未配置 API Key，使用内置模拟模型，诗句是预设的）"
    else:
        llm = RealLLM(base_url, api_key, model_name)
        mode = f"真实模式（{model_name} @ {base_url}）"

    # 改诗模式：把现成绝句改写成指定风格
    if args.rewrite or args.rewrite_file:
        run_rewrite_mode(args, llm, mode)
        return

    print("=" * 64)
    print("BIPro 最小演示：直接生成  vs  遮句重写")
    print(f"模式：{mode}")
    style_text = (f"「{args.style}」风格（已加载风格指纹）" if get_style_profile(args.style)
                  else (f"「{args.style}」风格" if args.style else "不限风格"))
    print(f"题目：《{args.title}》    风格：{style_text}    重写轮数上限：{args.rounds}    每句每轮候选数：{args.samples}")
    print("=" * 64)

    # 第一步：直接生成
    try:
        direct_lines = parse_poem(llm.write_poem(args.title, args.style))
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, TimeoutError) as exc:
        print(f"\n[错误] 调用模型失败：{exc}")
        print("请检查 BIPRO_API_KEY、BIPRO_BASE_URL、BIPRO_MODEL 是否正确，或加 --mock 用演示模式。")
        sys.exit(1)

    print("\n【1】直接生成")
    print_poem(direct_lines)
    direct_eval = evaluate(llm, args.title, direct_lines, args.style)
    print_report(direct_eval)

    if not direct_eval["fmt"]["ok"]:
        print("\n直接生成的结果连格式都不对，后续重写也难救回，先换个模型或温度再试。")
        sys.exit(0)

    # 第二步：遮句重写
    print(f"\n【2】遮句重写（revise，最多 {args.rounds} 轮，每句每轮 {args.samples} 个候选）")
    revised_lines, revised_eval, trace = revise(llm, args.title, direct_lines,
                                                args.rounds, args.samples, args.style)
    if not trace:
        print("  没有尝试任何重写。")
    for item in trace:
        flag = "✓ 采纳" if item["accepted"] else "✗ 放弃"
        if "old_total" in item:
            score_text = f"综合 {item['old_total']:.2f} -> {item['new_total']:.2f}；{item['reason']}"
        else:
            score_text = item["reason"]
        print(f"  [第{item['round']}轮 第{item['idx'] + 1}句 候选{item['sample']}] "
              f"「{item['old']}」->「{item['new']}」 {flag}  ({score_text})")

    # 第三步：两版对比
    print("\n【3】两版对比")
    print(f"  {pad('直接生成', 14)}{pad('遮句重写', 14)}")
    print(f"  {'-' * 10}    {'-' * 10}")
    for i in range(4):
        left = direct_lines[i] if i < len(direct_lines) else ""
        right = revised_lines[i] if i < len(revised_lines) else ""
        print(f"  {pad(left, 14)}{pad(right, 14)}")
    print()
    print("  重写版体检：")
    print_report(revised_eval, indent="  ")

    # 第四步：变化总结
    delta = revised_eval["total"] - direct_eval["total"]
    print("\n【4】总结")
    print(f"  综合分：{direct_eval['total']:.2f} -> {revised_eval['total']:.2f}（{delta:+.2f}）")
    if delta > 0:
        print("  结论：只靠“遮住一句重写 + 分数更高才替换”，不改模型权重也写出了更好的诗。")
    else:
        print("  结论：这轮重写没有找到更好的句子，说明推理扩展不是每次都稳赚，或演示模型未覆盖该题目。")
    if isinstance(llm, RealLLM):
        print(f"  调用次数：{llm.calls}，累计 token：输入 {llm.prompt_tokens} / 输出 {llm.completion_tokens}")
    else:
        print(f"  模拟调用次数：{llm.calls}（演示模式不消耗真实 token）")


if __name__ == "__main__":
    main()
