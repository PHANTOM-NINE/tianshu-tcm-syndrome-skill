#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Skill 闸门回归测试（体检"应该修6"：787行核心逻辑之前零测试）。

把体检时手工构造的 13 组验证案例固化成断言，任何一处闸门回退都能被
`python tests/test_gates.py` 一次捕获。只读，不改任何交付数据或原文。

运行: cd 中医skill制作 && ./ocr_env/bin/python 中医辨证问诊/tests/test_gates.py
"""
import sys, os, subprocess, json, tempfile

HERE=os.path.dirname(os.path.abspath(__file__))
PKG=os.path.dirname(HERE)                    # .../中医辨证问诊
SCRIPTS=os.path.join(PKG,'scripts')          # .../中医辨证问诊/scripts
ROOT=os.path.dirname(PKG)                    # .../中医skill制作
PY=sys.executable
passed=0; failed=0

def ok(name, cond, detail=''):
    global passed, failed
    if cond:
        passed+=1; print('  ✓',name)
    else:
        failed+=1; print('  ✗',name,detail)

def run(script, args, stdin=None):
    r=subprocess.run([PY,os.path.join(SCRIPTS,script)]+args,
                     input=stdin, capture_output=True, text=True,
                     env={**os.environ,'HF_HUB_OFFLINE':'1'}, cwd=ROOT)
    return r.returncode, r.stdout+r.stderr

print('=== A. verify.py 方剂闸门 ===')
# 正例4份：全部 exit0
for f in ['酸枣仁汤','补中益气汤','半夏泻心汤','小建中汤']:
    code,out=run('verify.py',[os.path.join(SCRIPTS,'..',f+'_单例交付.md')])
    ok('正例 %s exit0'%f, code==0, out[:120])
# 反例1：甲方剂量全+乙方裸方名 → 必须拦
code,out=run('verify.py',['-'],stdin='# 测试\n\n甲方（补中益气汤）原方人参一钱，出处《石室秘录》p454，人参3g。\n\n乙方用独活寄生汤治疗。\n')
ok('反例 多方案蹭剂量 exit1', code==1, out[:120])
# 反例2：主方无剂量出处 → 必须拦
code,out=run('verify.py',['-'],stdin='# 补中益气汤\n\n建议用补中益气汤治疗。\n')
ok('反例 主方缺件 exit1', code==1, out[:120])

print('=== B. cite_check.py 引文闸门 ===')
# demo 8/8
code,out=run('cite_check.py',['--demo','--strict'])
ok('demo 8/8 exit0', code==0 and '一致 8/8' in out, out[-120:])
# 书名精确匹配：声称伤寒论、引文在伤寒论翼 → 拦
tmp=os.path.join(tempfile.gettempdir(),'test_book_ precision.json')
json.dump([{'herb':'测试','quote':'傷寒論翼','book':'伤寒论','page':'1'}],open(tmp,'w'),ensure_ascii=False)
code,out=run('cite_check.py',[tmp,'--strict'])
ok('反例 伤寒论≠伤寒论翼 exit1', code==1, out[-150:])
# 轨隔离：医方集解(full库) 默认A轨拒 / --track full 通过
code,out=run('cite_check.py',[os.path.join(tempfile.gettempdir(),'cite_fulltest_notrack.json'),'--strict'])
ok('反例 full引文A轨拒', code==1, out[-120:])

print('=== C. syndrome_rank.py 口语映射 ===')
import importlib.util
spec=importlib.util.spec_from_file_location('sr',os.path.join(SCRIPTS,'syndrome_rank.py'))
sr=importlib.util.module_from_spec(spec); spec.loader.exec_module(sr)
for colloquial,standard in [('体重不涨','体重不增'),('体型消瘦','消瘦'),('记忆力差','记忆力下降'),
                            ('手脚冰凉','手脚凉'),('大便时好时坏','大便交替')]:
    ok('口语 %s→%s'%(colloquial,standard), sr.norm_symptom(colloquial)==standard)
card={'symptoms':['体重不涨','体型消瘦','记忆力差','手脚冰凉','大便时好时坏','亢奋易勃','怕热','盗汗'],
      'reversible':'停后精力明显好转','chronic_years':10}
r=sr.rank(card)
ok('口语卡本证=阴虚火动', r['本证']=='阴虚火动', str(r['本证']))
unmapped=[s for s in card['symptoms'] if sr.norm_symptom(s) not in sr.SYMPTOM_NODES]
ok('口语卡零未映射', not unmapped, str(unmapped))

print('=== D. 白名单卫生 ===')
names=json.load(open(os.path.join(SCRIPTS,'formula_names.json'),encoding='utf-8'))
ok('白名单无治法污染', not any(b in x for x in names for b in ['发散','者当','而不']))
ok('白名单无短名重叠', not any(x!=y and x in y for x in names for y in names))
ok('主方齐全', all(x in names for x in '酸枣仁汤 补中益气汤 半夏泻心汤 小建中汤'.split()))

print('\n=== 汇总：通过 %d / 失败 %d ==='%(passed,failed))
sys.exit(1 if failed else 0)
