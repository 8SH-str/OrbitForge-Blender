"""Offline multilingual scene routing using TF-IDF nearest neighbours."""
import argparse
from collections import Counter
import math
import re


# One labelled example per phrase. Extend with your own vocabulary.
EXAMPLES = {
    "forest": [
        "穿过山林和松树林的公路", "第一人称在林间小路骑行", "沿着弯曲的山路飞行",
        "户外风景自然景观大山", "森林公路沉浸式驾驶穿越", "山地树林自驾游",
        "秋天的树木和远山", "穿行在松树之间", "在林荫大道上开车",
        "forest road through pine trees", "mountain landscape", "drive through woodland",
        "cycling down a winding trail", "nature scenic ride"
    ],
    "gallery": [
        "水边的拱廊建筑漫游", "沿着走廊向前推进", "参观建筑空间和展馆",
        "穿过一座石柱长廊", "柱廊拱门和雕塑", "湖畔美术馆画廊漫步", "室外建筑运镜",
        "architecture walkthrough", "arched gallery", "stone arches and columns",
        "museum corridor", "walk through the colonnade"
    ],
    "car": [
        "汽车展示环绕车身", "汽车广告摄影棚", "拍一辆跑车轿车", "展示汽车轮毂外观", "车子环拍",
        "复古双门轿跑", "车展上拍摄新车", "展厅里的豪车", "车辆外观宣传片",
        "orbit a sports car", "automotive showroom", "coupe commercial", "vehicle showcase"
    ],
    "studio": [
        "产品转台展示动画", "商品旋转视频", "几何圆环艺术雕塑", "电商产品摄影",
        "模型预览三维打印", "环形扭带抽象艺术品", "product turntable", "ribbon sculpture",
        "rotating object", "3d model preview", "studio turntable"
    ]
}


def features(text):
    # Character pairs retain word order without requiring a Chinese tokenizer.
    out = Counter()
    for word in re.findall(r"[a-z]+|[\u4e00-\u9fff]+", text.lower()):
        if word.isascii():
            out[word] += 2
            if len(word)>4:
                for i in range(len(word)-3):
                    out[word[i:i+4]] += .35
        else:
            for i in range(len(word)):
                out[word[i]] += .22
                if i:
                    out[word[i-1:i+1]] += 2
    return out


def train():
    rows = [(label, features(s)) for label, samples in EXAMPLES.items() for s in samples]
    df = Counter(token for _, row in rows for token in row)
    weights = {k: 1+math.log((len(rows)+1)/(n+1)) for k,n in df.items()}

    def vector(row):
        raw = {k:v*weights[k] for k,v in row.items() if k in weights}
        norm = math.sqrt(sum(v*v for v in raw.values())) or 1
        return {k:v/norm for k,v in raw.items()}

    return [(label,vector(row)) for label,row in rows], vector


MODEL, vectorize = train()


def classify(text):
    query = features(text)
    v = vectorize(query)
    scores = {}
    for label,row in MODEL:
        if not any(query[k]>=1 and k in row for k in query):
            continue
        sim = sum(w*row.get(k,0) for k,w in v.items())
        scores.setdefault(label,[]).append(sim)
    if not scores:
        raise ValueError("未识别场景，请描述汽车、拱廊建筑、森林公路或产品转台。")
    return max(scores, key=lambda label: sum(x*x for x in sorted(scores[label])[-3:]))


def interpret(text):
    t = text.strip().lower()
    result = {"scene":classify(t)}
    for motion, pattern in [
        ("pov",r"第一人称|第一视角|沉浸|主观视角|\bpov\b|first.person"),
        ("crane",r"升高|升起|升降|上升|摇臂|crane|rise"),
        ("dolly",r"推近|推进|推镜|dolly|push.in"),
        ("orbit",r"环绕|环拍|绕拍|绕一圈|orbit")
    ]:
        if re.search(pattern,t):
            result["motion"] = motion
            break
    for theme, pattern in [
        ("porcelain",r"暖色|夕阳|日落|黄昏|秋天|红色|暖白|sunset|autumn|red\b|warm"),
        ("ink",r"紫色|暮色|蓝调|夜晚|夜景|dusk|purple|night"),
        ("midnight",r"白天|晴天|青色|蓝天|daylight|teal")
    ]:
        if re.search(pattern,t):
            result["theme"] = theme
            break
    for size, pattern in [("1080x1920",r"竖屏|竖版|9[:：]16|portrait|vertical"),
                          ("1280x720",r"横屏|横版|16[:：]9|landscape video|horizontal"),
                          ("1080x1080",r"方形|正方|1[:：]1\b|square")]:
        if re.search(pattern,t):
            result["size"] = size
            break
    dimensions = re.search(r"(\d{2,5})\s*[x×]\s*(\d{2,5})",t)
    if dimensions:
        result["size"] = "x".join(dimensions.groups())
    for key, pattern in [("seconds",r"(\d+(?:\.\d+)?)\s*(?:秒|s\b|seconds?\b)"),
                         ("fps",r"(\d+)\s*(?:fps|帧)")]:
        match = re.search(pattern,t)
        if match:
            result[key] = match.group(1)
    return result


def expand(argv):
    parser = argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    parser.add_argument("--prompt")
    parsed, rest = parser.parse_known_args(argv)
    if parsed.prompt is None:
        return rest
    try:
        fields = interpret(parsed.prompt)
    except ValueError as exc:
        parser.error(str(exc))
    print("Prompt:", fields)
    return [item for key,value in fields.items() for item in ("--"+key,value)] + rest
