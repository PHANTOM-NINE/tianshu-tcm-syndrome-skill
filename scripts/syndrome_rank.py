#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""L1.5 主次证排序器：把全身十问的答案，按加权规则排成本/标/兼三层。

解决的问题：过去"单主诉→单证型→单方"，多个症状靠临场串；本脚本把
"可逆性证据 / 定位症成组 / 久暂"变成可复现的加权，输出谁是本、谁是标、谁是兼。

用法:
  syndrome_rank.py 问诊卡.json          # 问诊卡是十维度答案的 JSON
  syndrome_rank.py --demo               # 内置"消瘦+手淫"例演示
  syndrome_rank.py 问诊卡.json --json   # 机器可读输出

问诊卡格式见 病例档案/_问诊卡模板.json。
"""
import json, sys, os, argparse

HERE=os.path.dirname(os.path.abspath(__file__))
ROOT=os.path.dirname(HERE)

# 症状关键词 → 病机节点（节点对应 config.pathogenesis_network 的规则）
SYMPTOM_NODES={
 '消瘦':['气血亏虚','脾虚不运'], '羸瘦':['肾精亏虚'], '体重不增':['脾虚不运'],
 '耳鸣':['肾精亏虚','阴虚火动'], '耳聋':['肾精亏虚'], '脱发':['精血亏虚'], '发质差':['精血亏虚'],
 '记忆力下降':['精血亏虚'], '健忘':['心脾两虚'], '目眩':['精血亏虚'], '视物不明':['肝血虚'],
 '亢奋易勃':['阴虚火动'], '阳事愈举':['阴虚火动'], '阳痿':['命门火衰'], '早泄':['命门火衰'],
 '遗精':['肾精亏虚'], '腰酸':['肾虚'], '腰痛':['肾虚'], '膝软':['肾虚'],
 '怕冷':['阳虚'], '手脚凉':['阳虚'], '怕热':['阴虚火动'], '五心烦热':['阴虚火动'],
 '盗汗':['阴虚火动'], '自汗':['气虚'], '口干':['阴虚火动'], '口渴':['阴虚火动'],
 '乏力':['气虚'], '倦怠':['脾虚不运'], '少气懒言':['气虚'],
 '便溏':['脾虚不运'], '便秘':['津亏'], '完谷不化':['脾肾阳虚'], '大便交替':['寒热错杂','脾虚不运'],
 '食少':['脾虚不运'], '食欲差':['脾虚不运'], '食后腹胀':['脾虚不运'], '不吸收':['脾虚不运'],
 '心下痞':['寒热错杂'], '胁痛':['少阳证'], '胸满':['痰湿'], '口苦':['少阳证'],
 '多梦':['心神不宁'], '失眠':['阴虚火动'], '入睡难':['阴虚火动'], '易醒':['心脾两虚'],
 '痰多':['痰湿'], '口黏':['痰湿'],
}

# 口语别名 → 标准症状词（体检"应该修4"：解决"答案与使用者具体情况对不上"）
# 用户描述往往是口语（体重不涨/手脚冰凉/记忆力差），映射表只认标准词会漏映射。
COLLOQUIAL_ALIAS={
 '体重不涨':'体重不增','体重不增':'体重不增','长不胖':'体重不增','吃不胖':'体重不增',
 '体型消瘦':'消瘦','太瘦':'消瘦','偏瘦':'消瘦','瘦弱':'消瘦','一直瘦':'消瘦',
 '记忆力差':'记忆力下降','记性差':'记忆力下降','记不住':'记忆力下降','健忘':'健忘',
 '手脚冰凉':'手脚凉','手脚发凉':'手脚凉','手脚冷':'手脚凉','四肢冰凉':'手脚凉',
 '大便时好时坏':'大便交替','大便不规律':'大便交替','便溏便秘交替':'大便交替',
 '怕冷':'怕冷','畏寒':'怕冷','发冷':'怕冷',
 '怕热':'怕热','怕烦热':'怕热','烦热':'五心烦热',
 '没力气':'乏力','没劲':'乏力','疲倦':'乏力','疲劳':'乏力',
 '吸收不好':'不吸收','不吸收':'不吸收','吃了不吸收':'不吸收',
 '睡不好':'失眠','睡不沉':'失眠','多梦':'多梦',
 '耳鸣':'耳鸣','听力下降':'耳聋','耳朵背':'耳聋',
 '掉头发':'脱发','脱发':'脱发','发质不好':'发质差',
 '腰酸':'腰酸','腰疼':'腰痛','膝盖软':'膝软',
 '口干':'口干','口渴':'口渴','嘴干':'口干',
 '出虚汗':'自汗','爱出汗':'自汗','盗汗':'盗汗',
 '肚子胀':'食后腹胀','腹胀':'食后腹胀','没食欲':'食欲差','不想吃':'食欲差',
}

def norm_symptom(s):
    """口语→标准词；再做受控子串匹配（标准词出现在描述里，或反之）。"""
    if s in SYMPTOM_NODES: return s
    if s in COLLOQUIAL_ALIAS:
        alias=COLLOQUIAL_ALIAS[s]
        return alias if alias in SYMPTOM_NODES else s
    # 子串兜底：标准词整体出现在用户描述里（如"最近手脚凉得厉害"），取最长匹配
    cands=[k for k in SYMPTOM_NODES if k in s or s in k]
    if cands: return max(cands,key=len)
    # 口语别名也参与子串兜底
    for colloquial,standard in COLLOQUIAL_ALIAS.items():
        if colloquial in s and standard in SYMPTOM_NODES:
            return standard
    return s

# 定位症成组规则：这些节点若同时命中多个症状，权重升级（定位确凿）
LOCALIZING_GROUPS={
 '精血亏虚':['耳鸣','脱发','记忆力下降','目眩'],
 '肾精亏虚':['耳鸣','遗精','腰酸','膝软','耳聋'],
 '阴虚火动':['亢奋易勃','盗汗','怕热','口干','五心烦热'],
 '脾虚不运':['食少','便溏','乏力','不吸收','食后腹胀'],
}

# 加权：可逆性证据 > 定位症成组 > 久暂 > 单症
W_REVERSIBLE=6.0   # 停某行为后明显好转 → 该行为对应的病机节点列本证
W_LOCALIZE=2.0     # 定位症每多命中一个（成组）加分
W_CHRONIC=3.0      # 久病（>1年）加分
W_BASE=1.0         # 单症基础分

# 可逆性探针：行为 → 对应病机节点
REVERSIBLE_probe={
 '停后精力明显好转':'肾精亏虚',
 '节欲后好转':'肾精亏虚',
 '停某药后好转':'药不对证',
}

def rank(card):
    """card: dict，含 symptoms(list)、reversible(str,可选)、chronic_years(num,可选)"""
    symptoms=card.get('symptoms',[])
    rev=card.get('reversible','')
    chronic=card.get('chronic_years',0) or 0

    # 1. 逐症状映射到节点，累计基础分
    scores={}
    hits={}
    normed=[norm_symptom(s) for s in symptoms]   # 口语→标准词（修4）
    for s in normed:
        nodes=SYMPTOM_NODES.get(s,[])
        for n in nodes:
            scores[n]=scores.get(n,0)+W_BASE
            hits.setdefault(n,[]).append(s)

    # 2. 定位症成组加权（在归一后的症状上判定）
    for node,group in LOCALIZING_GROUPS.items():
        matched=[s for s in group if s in normed]
        if len(matched)>=2:
            scores[node]=scores.get(node,0)+W_LOCALIZE*len(matched)
            hits.setdefault(node,[]).extend(['(成组)'+m for m in matched])

    # 3. 久病加权（久病多虚、及肾、成劳）
    if chronic>=1:
        for n in ['肾精亏虚','精血亏虚','气血亏虚']:
            if n in scores:
                scores[n]+=W_CHRONIC

    # 4. 可逆性证据（最强）
    rev_node=REVERSIBLE_probe.get(rev)
    if rev_node:
        scores[rev_node]=scores.get(rev_node,0)+W_REVERSIBLE
        hits.setdefault(rev_node,[]).append('[可逆性强证据:'+rev+']')

    if not scores:
        return {'本证':None,'标证':[],'兼证':[],'说明':'症状未映射到任何已知病机节点，需人工辨证或补充全身十问。','scores':{}}

    # 5. 排序分层：最高分=本证；次高=标证；其余=兼证
    ranked=sorted(scores.items(),key=lambda x:-x[1])
    top=ranked[0]
    ben=top[0]
    biao=[n for n,s in ranked[1:] if s>=top[1]*0.6]
    jian=[n for n,s in ranked[1:] if s<top[1]*0.6]
    return {
      '本证':ben,
      '标证':biao,
      '兼证':jian,
      '加权依据':{
        '可逆性':rev or '未提供',
        '久病年数':chronic,
        '定位症成组':{n:[s for s in hits.get(n,[]) if s.startswith('(成组)')] for n in LOCALIZING_GROUPS if any(x.startswith('(成组)') for x in hits.get(n,[]))}
      },
      'scores':{n:round(s,1) for n,s in ranked},
      '证据映射':{n:hits.get(n,[]) for n,_ in ranked},
      '说明':'加权优先级：可逆性证据(6)>定位症成组(2/症)>久病(3)>单症(1)。现代医学排查不在此脚本内，须人工叠加。'
    }

DEMO={
 '主诉':'33岁男，一直消瘦，怎么吃体重都不涨；近追问出经常手淫10年',
 'symptoms':['消瘦','体重不增','耳鸣','脱发','记忆力下降','亢奋易勃','盗汗','怕热','口干','乏力','少气懒言','手脚凉','大便交替','不吸收'],
 'reversible':'停后精力明显好转',
 'chronic_years':10
}

def fmt(res):
    out=[]
    out.append('主诉：'+DEMO['主诉'] if res is _demo_flag else '')
    out.append('【本证】'+str(res['本证']))
    out.append('【标证】'+('、'.join(res['标证']) or '无'))
    out.append('【兼证】'+('、'.join(res['兼证']) or '无'))
    out.append('')
    out.append('加权分数：')
    for n,s in res['scores'].items():
        out.append('  %-10s %6.1f  %s'%(n,s,','.join(res['证据映射'].get(n,[])[:6])))
    out.append('')
    out.append('加权依据：'+json.dumps(res['加权依据'],ensure_ascii=False))
    out.append(res['说明'])
    return '\n'.join(x for x in out if x!='')

_demo_flag=object()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('card',nargs='?',help='问诊卡 JSON 路径')
    ap.add_argument('--demo',action='store_true')
    ap.add_argument('--json',action='store_true',dest='as_json')
    a=ap.parse_args()
    if a.demo:
        res=rank(DEMO)
        if a.as_json:
            print(json.dumps({'card':DEMO,'result':res},ensure_ascii=False,indent=2))
        else:
            print('=== DEMO：消瘦+手淫例 ==='); print(fmt(res))
        return
    if not a.card:
        ap.error('需给问诊卡 JSON 或用 --demo')
    card=json.load(open(a.card,encoding='utf-8'))
    res=rank(card)
    if a.as_json:
        print(json.dumps({'card':card,'result':res},ensure_ascii=False,indent=2))
    else:
        print(fmt(res))

if __name__=='__main__': main()
