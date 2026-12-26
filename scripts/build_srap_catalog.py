# -*- coding: utf-8 -*-
"""
SRAP 目录索引生成器
====================

功能：
  1. 扫描本地《星球阁存档计划》目录，按 [主][核][专][常][档][码] 层级收集文件
  2. 只读取文件元数据与非空白字符数，不读取、不输出任何正文
  3. 依据下方 META 中人工审定的说明与索引公开策略，生成 srap/srap_catalog.json
  4. 供 /srap/ 目录页与首页全站搜索使用（搜索只收录标题与说明）

用法：
  python scripts/build_srap_catalog.py                 # 默认读取仓库同级的《星球阁存档计划》
  python scripts/build_srap_catalog.py --srap-dir "D:\\...\\星球阁存档计划"
  python scripts/build_srap_catalog.py --dry           # 只打印统计，不写文件
"""

import os
import re
import json
import sys
import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
OUT_JSON = os.path.join(PROJECT_ROOT, 'srap', 'srap_catalog.json')
DEFAULT_SRAP_DIR = os.path.join(
    os.path.dirname(os.path.dirname(PROJECT_ROOT)), '星球阁存档计划')

LEVELS = [
    {'id': 'zhu', 'mark': '主', 'name': '核心资料', 'order': 0,
     'desc': '官网文字、条例、历史与成员资料的总汇。'},
    {'id': 'he', 'mark': '核', 'name': '核心资料（外部与专题）', 'order': 1,
     'desc': '星球圈外部资料、视频文字描述、事件记录与统计数据。'},
    {'id': 'zhuan', 'mark': '专', 'name': '专题分析', 'order': 2,
     'desc': '专题对话、口述史与专题研究，多数需授权查阅。'},
    {'id': 'chang', 'mark': '常', 'name': '日常聊天', 'order': 3,
     'desc': '日常群聊记录，仅公开文件名，索引与正文不公开。'},
    {'id': 'dang', 'mark': '档', 'name': '杂项留档', 'order': 4,
     'desc': '外部参考、跨圈资料与不入字数统计的留档。'},
    {'id': 'ma', 'mark': '码', 'name': '代码与记录', 'order': 5,
     'desc': '存档维护脚本、字数统计与仓库提交记录。'},
]
LEVEL_BY_MARK = {lv['mark']: lv for lv in LEVELS}

# 人工审定的元数据：相对路径 → 说明 / 已公开索引名称 / 未公开条数 / 备注 / 检索范围
# chapters 只放“已确认可公开”的索引名称（文件内小标题、文章标题），绝不写入正文。
META = {
    '[主]星球阁相关文字资料.txt': {
        'summary': 'SRAP 的核心卷：存档说明、官网文字资料、历代条例、成员历史与大事年表。',
        # 索引名称按文件内各篇文章/页面的原始标题逐条列出。
        # 只排除聊天片段、私人通信与个人信息段落，标题本身不涉及隐私的一律公开。
        'chapters': [
            '关于此资料的历史',
            '星球阁主群及附属群聊管制一般条例',
            '星球阁处罚条例',
            '星球阁成员分类',
            '星球阁分组织',
            '关于快手星球动画圈低创低俗风气的蔓延',
            '星球圈绘画守则（初稿）',
            'Earth-2的历史',
            'Maugfy的历史',
            '水益的历史',
            '青菜的历史',
            'Nsakrty的历史',
            'Nsakrty对军武阁的评论',
            '星球阁大事年表时间线',
            '星球地理：探索地理奥秘的趣味组织',
            '星球阁代表作',
            '2023年审核员考核要求（现已停用）',
            'Acubens-A、天白等人撰写的转型运动历史',
            '2024年3月9日Earth-1对LESH事件的声明（原文）',
            '我对目前星球圈的看法',
            '关于目前星球阁衰落的主要原因',
            '星球阁主群成员在线人数统计',
            '组织成员创作动力不足及制约因素研究',
            'GYR Introduction',
            '关于地球二的事件',
            '星球阁成员视频制作领域统计 2026-03',
            '补档：2023年LESH事件末期FAST-SRP群建立的群公告',
            'S9SNS事件第二阶段',
            '对于星球阁内乱象的处理方法',
            '给现在的SRPN成员一些建议',
            '星球阁入阁指南',
            '随笔：关于星球圈现状的一些补充说明',
            '《星武互不侵犯条约》',
            '星球阁历任阁主',
            '成员别名资料补充',
            '什么是星球地理杯？',
            '第二届“星球地理”杯 报名开始！（地铁及城市版赛事）',
            '星球地理杯3',
            '第六届SRPG-SRPN合作联赛：复古极速版（国庆中秋限定）',
            '第七届SRPG-SRPN合作联赛：默契与配合（1000-day特别版）',
            '轩辕十四个人历史',
            '星球阁主群管理员行事规则(V0.1)',
            '星球理科（SRMP）条例',
            '星球理科申请加入试卷-七年级（共40分）',
            '星球理科申请加入试卷-八年级（共40分）',
            '小北君（CastorAa）的早期历史',
            '星球阁主群管理员新人审核相关章程(试行版)',
            '地球君与星球阁の故事',
            '极光自传',
            '论星球圈现状的根本原因',
            '星球阁新高层安排',
            '星球阁高层/管理层成员职务明细表 2026-12版',
        ],
        'chapters_hidden': 0,
        'note': '索引名称为文件内部各篇文章与页面的原始标题；聊天片段、私人通信与个人信息段落未单列名称。',
    },
    '[核]星球圈有关文字资料.txt': {
        'summary': '星球圈其他组织与圈层的外部文字资料汇编。',
        'chapters': [
            '星联阁历史',
            '昴星阁历史脉络',
            '昴星阁（PSPN）历史（注：未完成）',
            '昴星阁时间线（注：图片经AI转文字）',
            'B站角度的PlanetBall历史',
            '星球球(planetball)是什么？',
            '昴星阁现存及其历史各部分人员表格',
            '星联阁历任阁主(截止到2026.09.06)',
            '为什么在星球圈发展附属是极其低效的？',
            '关于星球动画的定义与整治',
            '昴星阁重心转移为什么会发生？',
            '昴星阁为何能持续活跃——抖音星圈和B站星圈的本质区别',
            '毕星阁（弦星联合）负责人访谈与组织沿革资料',
            '[手稿转录]我的历史——个人自述（写于2023年，仿《星球阁编年史》而作）',
            '【手稿转录】关于“星球圈”的手写笔记与文件（共13张照片）',
            '关于昴宿二的联合声明',
            '洛雨稠、开阳补充资料（SCC与前沿社历史、星天雪星社群体系）',
            '超新星的诱惑——回归星圈淡泊名利的本质',
        ],
        'chapters_hidden': 4,
        'note': '按外部文档原文标题逐篇列出；私人私信、更正请求、隐私信息与聊天记录段落未单列名称。',
    },
    '[核]星球阁成员视频文字描述.txt': {
        'summary': '代表作品的逐段文字转述，按发布时间排列。',
        'chapters': [
            '地球：草',
            '地球已黑化(bushi)',
            '“小曲一响，理科登场”',
            'K型恒星的生命历程',
            '一无所知',
            '只要我跑的够快，太阳就晒不到我',
            '论一个月球有多重要',
            '月球：没想到吧我会透视',
            '腐化危机第一集：地球带着水星和金星转移了',
            '黑洞危机（第一集）',
            '[动画制作·对决]这地球玩儿不起啊',
            '《凸透镜》',
            '地理——我国气候',
            '“简单的”三角恒等变换？',
            '星球阁新闻联播（第一期）',
            '星球阁新闻联播（第二期）',
            '星球阁新闻联播（第三期）',
            '星球阁新闻联播（第四期）',
            '星球阁新闻联播（第五期）',
            '星球阁新闻联播（第六期）',
            '星球阁新闻联播（第七期）',
            '星球阁新闻联播（第八期）',
            '星球阁新闻联播（2020.9.25）',
            '黑洞危机（第四集）',
            '黑洞危机（第11集）',
            '黑洞危机（第20集）',
            '黑洞危机（第31集）',
            '黑洞危机（第40集）',
            '黑洞危机（完结）',
        ],
        'chapters_hidden': 0,
        'note': '索引名称为各条视频的原始标题（已去掉话题标签）；无标题或纯话题标签的条目未列出。',
    },
    '[核]星球阁相关事件聊天记录合集.txt': {
        'summary': '重大事件期间的第一手群聊记录合集。',
        'chapters': [],
        'chapters_hidden': 2,
        'note': '聊天记录按事件与时间排列，索引名称涉及具体事件，暂不公开。',
    },
    '[核]星球阁粉丝统计260731.csv': {
        'summary': '40 余位成员在 66 个时间节点的粉丝数序列（2019-03-04 至 2026-08-01）。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '数据表，无索引。',
    },
    '[核]群聊聊天记录（总结版）.txt': {
        'summary': '长篇群聊的结构化摘要。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '摘要按时间排列，无索引。',
    },
    '专题分析/[专]2020-2022年星球圈早期事件切片.txt': {
        'summary': '2020—2022 年两起早期事件的截图整理与口述。',
        'chapters': [],
        'chapters_hidden': 2,
        'note': '含私人冲突与敏感事件，索引名称不公开。',
        'sensitive': True,
    },
    '专题分析/[专]2026年2月28日Nsakrty和水益的对话.txt': {
        'summary': '高层专题对话记录。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '对话原文按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]2026年4月11日主群关于前后星球圈问题的讨论和各路星球圈口述史.txt': {
        'summary': '主群关于星球圈问题与各路口述史的讨论记录。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '对话原文按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]2026年4月19日Nsakrty和Acubens-A的对话.txt': {
        'summary': '高层专题对话记录。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '对话原文按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]2026年9月12日Nsakrty和水益、银杏的对话.txt': {
        'summary': '高层专题对话记录。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '对话原文按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]Acu小群关于Earth-2的讨论记录合集.txt': {
        'summary': '小群关于 Earth-2 的讨论记录合集。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '对话原文按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]B站星球圈知识体系推翻星知司的历程的聊天记录口述.txt': {
        'summary': 'B 站星球圈知识体系与星知司相关历程的口述整理。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '口述按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]XF历史.txt': {
        'summary': 'XF 本人提供并授权收录的历史自述。',
        'chapters': ['2025年', '2026年'],
        'chapters_hidden': 0,
        'note': '按年份分章；涉及隐私的事件未单列标题。',
        'sensitive': True,
    },
    '专题分析/[专]关于Acubens-A的粉丝焦虑和星球阁整体组织认同困局的多方对话文本.txt': {
        'summary': '关于粉丝焦虑与组织认同困局的多方对话文本。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '多方对话按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]关于星球圈各方面尤其是天文圈学术氛围方面的谈话研究.txt': {
        'summary': '关于星球圈与天文圈学术氛围的谈话研究。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '对话原文按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]星球圈两条主要叙事的交流与激烈交锋.txt': {
        'summary': '星球圈两条主要叙事的辩论记录。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '辩论按时间排列，无索引。',
        'sensitive': True,
    },
    '专题分析/[专]星球阁聊天记录切片散记和资料合集.txt': {
        'summary': '2020—2023 年群聊切片与古早资料合集。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '按切片与时间排列，无索引。',
        'sensitive': True,
    },
    '杂项/[档]尘蔚立场的中文天文协会wiki.txt': {
        'summary': '外部立场资料：中文天文协会 wiki 的镜像文本。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '外部 wiki 文本，无索引。',
    },
    '杂项/[档]抖音风圈编年史-第二版.txt': {
        'summary': '气象圈（风圈）历史编年史，阁外作者整理。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '外部编年史，按年份叙述，无索引。',
    },
    '杂项/[档]昴星阁QQ总部2026年8月25日-26日暑期日常聊天记录.txt': {
        'summary': '外部组织日常聊天记录，仅登记文件名。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '聊天记录按时间排列，无索引。',
        'title_only': True,
    },
    '杂项/[档]浅谈Maugfy近期地理抽象科普视频中的知识错误(PDF转文字).txt': {
        'summary': '外部评论文章：地理科普视频中的知识错误（PDF 转文字）。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '评论文本，无索引。',
    },
    '杂项/[档]狗头圈相关资料.txt': {
        'summary': '狗头圈历史资料汇编，阁外作者整理。',
        'chapters': ['狗头和狗头圈的起源', '狗头圈的崛起：花粉时代',
                     '补充篇', '原视频结尾补充内容'],
        'chapters_hidden': 0,
        'note': '按原视频分段整理。',
    },
    '杂项/[档]前沿社与茶花社资料汇编.txt': {
        'summary': '前沿社及其成员社（球社、茶花社、正弦社、无理数社）的宣言、社规、改革条例、历史概要与群规原文汇编。',
        'chapters': [
            '球社历史（含猫站重大事件）',
            '社区联合社规（第一版）',
            '联合调理细则',
            '贰零贰伍年第一次改革条例',
            '茶花社第三次改革事宜公报',
            '茶花（重制版）',
            '茶花社对于任期方面的细节表',
            '弦理工艺管理员考试（第一版）',
            '合作条约',
            '与正弦方面的合作条例',
            '联合社区宣言·第二版（二六宣言）',
            '前沿联合社区宣言·二六法案',
            '无理数社区QQ群群规 V1.9.1.0',
            '无理数社区QQ群群规 V1.9.4.0（尹羿修正版）',
        ],
        'chapters_hidden': 0,
        'note': '原件为 PDF/DOCX，此处为文字转录；重复版本与无关文件未重复收录，详见文末附表。',
    },
    '杂项/[码]SRAP字数统计.txt': {
        'summary': 'SRAP 字数统计脚本与历次口径数据。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '代码与数据，无索引。',
    },
    '杂项/[码]星球阁官网git提交记录.txt': {
        'summary': '星球阁官网仓库的提交记录导出。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '提交记录，无索引。',
    },
    '杂项/[码]星球阁非官方文档站git提交记录.txt': {
        'summary': '本站仓库的提交记录导出。',
        'chapters': [],
        'chapters_hidden': 0,
        'note': '提交记录，无索引。',
    },
}

# [常] 整类只公开文件名与文件元数据：不写说明性文字、不参与说明检索、不列索引
CHANG_SUMMARY = '日常聊天记录：仅公开文件名，索引与正文不公开。'
CHANG_NOTE = '该文件属日常聊天，仅登记文件名，不提供索引。'


def _title_from_name(name):
    base = os.path.splitext(name)[0]
    return re.sub(r'^\[[主核专常档码]\]', '', base)


def _count_chars(path):
    n = 0
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            for chunk in iter(lambda: f.read(1 << 20), ''):
                n += len(re.sub(r'\s', '', chunk))
    except Exception:
        return 0
    return n


def _is_chat(name, summary):
    keys = ('聊天', '对话', '讨论', '记录', '口述', '交锋')
    return any(k in name for k in keys) or any(k in summary for k in keys)


def _type_of(rel, name):
    if name.lower().endswith('.csv'):
        return '数据表'
    if 'git提交记录' in name or '字数统计' in name:
        return '维护记录'
    if rel.startswith('日常聊天/') or _is_chat(name, ''):
        return '对话记录'
    return '文档'


def scan(srap_dir):
    files = []
    for root, dirs, names in os.walk(srap_dir):
        # 不收录维护脚本与提示词目录
        dirs[:] = [d for d in dirs if d not in ('script', 'skills', '__pycache__')]
        for name in sorted(names):
            if not name.lower().endswith(('.txt', '.csv')):
                continue
            mark = re.match(r'^\[([主核专常档码])\]', name)
            if not mark:
                continue
            level = mark.group(1)
            path = os.path.join(root, name)
            rel = os.path.relpath(path, srap_dir).replace('\\', '/')
            try:
                st = os.stat(path)
            except Exception:
                continue
            meta = META.get(rel, {})
            is_chang = level == '常'
            summary = CHANG_SUMMARY if is_chang else meta.get('summary', '')
            chapters = [] if is_chang else meta.get('chapters', [])
            hidden = 0 if is_chang else meta.get('chapters_hidden', 0)
            note = CHANG_NOTE if is_chang else meta.get('note', '')
            files.append({
                'id': 'f%02d' % (len(files) + 1),
                'level': level,
                'level_id': LEVEL_BY_MARK[level]['id'],
                'title': _title_from_name(name),
                'file': name,
                'folder': os.path.dirname(rel).replace('/', ''),
                'date': datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d'),
                'size': st.st_size,
                'chars': _count_chars(path),
                'type': _type_of(rel, name),
                'summary': summary,
                'chapters': chapters,
                'chapters_hidden': hidden,
                'note': note,
                'sensitive': is_chang or bool(meta.get('sensitive')),
                # title_only：只允许按文件名检索，说明文字不进检索域
                'title_only': is_chang or bool(meta.get('title_only')),
            })
    order = {lv['mark']: lv['order'] for lv in LEVELS}
    files.sort(key=lambda f: (order[f['level']], f['date'] == '', f['date'], f['title']))
    for i, f in enumerate(files):
        f['id'] = 'f%02d' % (i + 1)
    return files


def build(srap_dir):
    files = scan(srap_dir)
    counted = [f for f in files if f['level'] in ('主', '核', '专', '常')]
    data = {
        'version': 'SRAP261213A',
        'generated_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'levels': LEVELS,
        'files': files,
        'stats': {
            'files': len(files),
            'chars': sum(f['chars'] for f in files),
            'counted_files': len(counted),
            'counted_chars': sum(f['chars'] for f in counted),
        },
        'stats_note': '字数按本地当前文件实时统计（非空白字符）；与 SRAP261213A 发布口径的差异来自之后更新的文件。',
        'notice': '本目录只公开文件名、层级、日期、字数与已审核的索引标题，不含正文；'
                  '[专] 与 [常] 等对话类资料需授权查阅。',
    }
    return data


def main():
    arg_dir = None
    for i, a in enumerate(sys.argv):
        if a == '--srap-dir' and i + 1 < len(sys.argv):
            arg_dir = sys.argv[i + 1]
    srap_dir = os.path.abspath(arg_dir or DEFAULT_SRAP_DIR)
    if not os.path.isdir(srap_dir):
        print('[ERR] 找不到 SRAP 目录：' + srap_dir)
        sys.exit(1)
    data = build(srap_dir)
    if '--dry' in sys.argv:
        print(json.dumps(data, ensure_ascii=False, indent=2)[:2000])
        print('[INFO] %d 个文件，%d 个层级' % (len(data['files']), len(data['levels'])))
        return
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print('[OK] 已生成 ' + OUT_JSON)
    print('     文件 %d 个 · [主核专常] %d 个 / %d 有效字符 · 全层级 %d 有效字符'
          % (data['stats']['files'], data['stats']['counted_files'],
             data['stats']['counted_chars'], data['stats']['chars']))


if __name__ == '__main__':
    main()
