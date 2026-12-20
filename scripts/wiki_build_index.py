# -*- coding: utf-8 -*-
"""
Wiki 主页条目索引生成器
========================

功能：
  1. 读取 wiki/wiki_catalog.json 中的分类目录，决定每个 wiki 条目的分类顺序与显示名
  2. 扫描 wiki/*.md 与 docs/ 下的文章，从 YAML frontmatter 读取标题，首段摘取 140 字摘要
  3. 输出 wiki/wiki_index.json：分类清单 + 检索用紧凑条目（不含摘要），供首页与搜索使用
  4. 输出 wiki/index/<n>.json：按分类切分的数据分片，带内容哈希版本，供首页按需分段加载

说明：
  - 分类与排序完全由 wiki_catalog.json 决定（手改该文件即可调整分类/顺序/显示名）。
  - wiki_intro.md 仅是旧的"链接索引"页，已不在索引管线中，仅通过 EXCLUDE_SLUGS 防止被收录。

用法：
  python scripts/wiki_build_index.py        # 默认生成 JSON + JS 快照
  python scripts/wiki_build_index.py --dry  # 只打印，不写文件
"""

import os
import re
import json
import sys
import datetime
import hashlib
from html import escape

# 脚本位于根目录 scripts/ 下，wiki 目录在 scripts 的上一级
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
WIKI_DIR = os.path.join(PROJECT_ROOT, 'wiki')
DOCS_DIR = os.path.join(PROJECT_ROOT, 'docs')
CATALOG_JSON = os.path.join(WIKI_DIR, 'wiki_catalog.json')
SRAP_CATALOG = os.path.join(PROJECT_ROOT, 'srap', 'srap_catalog.json')
OUT_JSON = os.path.join(WIKI_DIR, 'wiki_index.json')
OUT_DIR = os.path.join(WIKI_DIR, 'index')

# 文章区（docs/）分组：文件名 → 分组名。未列出的默认归入「星球圈相关」。
DOC_GROUPS = {
    'SRP-PL': '技术与规范',
    'ptcd': '技术与规范',
    'tutorial': '技术与规范',
    'zrmfzm': '技术与规范',
    'rsc': '城市介绍',
    'sls': '城市介绍',
    'jyr': '城市介绍',
    'top': '其他',
    'transformAnalyzing': '其他',
    'transformation': '其他',
    'conflictRes': '其他',
    'srapArchivalAnalysis': 'SRAP研究',
    'srapInformationAnalysis': 'SRAP研究',
    'srapSourceAnalysis': 'SRAP研究',
    'srapWordCountHistory': 'SRAP研究',
    'srpnForceGraph': 'SRAP研究',
}
DOC_GROUP_ORDER = ['星球圈相关', '技术与规范', 'SRAP研究', '城市介绍', '其他']

# 外站导航：站点 → 分区 → 链接。不抓取正文，只挂标题、简介与外链，合并成一个分类。
# 二级结构（site + section）用于提高导航颗粒度：新增站点往 EXTERNAL_SITES 追加一项即可。
EXTERNAL_SITE_NAME = '外站导航'
EXTERNAL_SITE_ID = 'ext'
EXTERNAL_SITES = [
    {
        'name': '星球阁官网',
        'home': 'https://srpn.top/',
        'sections': [
            ('总览与人员', [
                ('星球阁官网首页', '官网入口：组织简介、成员名单、加入方式与基本数据。', 'https://srpn.top/'),
                ('星球阁历史', '官方通史，从2019年建阁讲起，按年份分章。', 'https://srpn.top/srpn/history'),
                ('星球阁时间轴', '按日期排列的大事记，适合快速定位事件发生时间。', 'https://srpn.top/srpn/timeline.html'),
                ('星球阁成员分类', '阁主、副阁主、管理员等职务层级的官方说明。', 'https://srpn.top/srpn/memClass'),
                ('星球阁主群管理员行事规则', '主群管理员的职责边界与日常操作规范。', 'https://srpn.top/srpn/moderatorRule'),
                ('星球阁的代表作品', '成员代表作品的官方展示页。', 'https://srpn.top/masterpiece.html'),
            ]),
            ('条例与规则', [
                ('星球阁现行条例', '现行《星球阁主群及附属群聊管制一般条例》全文。', 'https://srpn.top/srpn/TL.html'),
                ('星球阁旧版条例备份页', '已废止的《星球阁条例》历代版本存档，仅作查证。', 'https://srpn.top/srpn/TL_old.html'),
                ('星球阁处罚条例', '随《星球阁条例》废止的处罚条例，页面保留废止说明与历史条款。', 'https://srpn.top/srpn/violations'),
                ('星球阁旧处罚条例备份页', '旧版处罚条例与历史处罚标准存档。', 'https://srpn.top/srpn/violations_old.html'),
            ]),
            ('附属组织', [
                ('星球阁的附属组织', '分组织总览：星球地理等分支的定位与现状。', 'https://srpn.top/affiliateed/affiliateed'),
                ('星球地理', '分组织星球地理（SRPG）的介绍页。', 'https://srpn.top/affiliateed/srpg'),
            ]),
            ('站点与其他', [
                ('网页统计页面', '官网访问量统计。', 'https://srpn.top/traffic.html'),
                ('测试页面', '官网的测试页（/test），放的是《星球阁历史》三版文本的逐段差异对照，草稿性质，不作正式条目。', 'https://srpn.top/test'),
            ]),
        ],
    },
    {
        'name': '成员与友站',
        'home': 'https://srpn.top/',
        'sections': [
            ('友情链接', [
                ('Earth-2的网站', 'Earth-2 的个人网站。', 'https://e2.rth1.xyz'),
                ('Maugfy的网站', 'Maugfy 的个人网站。', 'https://maugfy.srpn.top'),
                ('斗宿五的网站', '斗宿五的个人网站。', 'https://tau-sgr.mysxl.cn/'),
                ('新智彗星的网站', '新智彗星的个人网站。', 'https://huixing.rth1.xyz/'),
                ('DeltaForceE014的网站', 'DeltaForceE014 的个人网站。', 'https://srpne014.github.io/'),
                ('老坛衫菜的网站', '老坛衫菜的个人网站。', 'https://ar24.rth1.xyz'),
                ('小红石里的网站', '小红石里的个人网站。', 'https://lrs.rth1.xyz'),
                ('Mangod_Zhang的网站', 'Mangod_Zhang 的个人网站。', 'https://mgd-personal.rth1.xyz/'),
                ('星联阁官网', '星联阁（SKDC）官方网站。', 'https://skdc.rth1.xyz/'),
                ('开阳（北斗六）的网站', '星天雪星社负责人开阳的个人网站。', 'https://mizar666.github.io/skfd-communicate.io/index.html'),
            ]),
        ],
    },
]
# docs/ 下不作为文章收录的文件（首页、模板等）
DOC_EXCLUDE = {'index', 'wiki_intro', 'README'} 

EXCLUDE_SLUGS = {'wiki_intro'}


def extract_frontmatter_and_body(content):
    if not content.startswith('---'):
        return {}, content
    lines = content.split('\n')
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == '---':
            end = i
            break
    if end is None:
        return {}, content
    fm_text = '\n'.join(lines[1:end])
    body = '\n'.join(lines[end + 1:]).lstrip('\n')

    # 极简 YAML 解析（只处理 title/author/keywords 等单行键值，customExtraContent 多行忽略）
    fm = {}
    multi_key = None
    multi_buf = []
    for raw in fm_text.split('\n'):
        line = raw.rstrip()
        # 跳过多行竖线块（如 customExtraContent: |）
        if multi_key is not None:
            if line and not line.startswith(' ') and not line.startswith('\t') and ':' in line:
                fm[multi_key] = '\n'.join(multi_buf).strip()
                multi_key = None
                multi_buf = []
            else:
                multi_buf.append(line)
                continue
        m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$', line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        # aliases / searchAliases 允许「空值 + 缩进 - 列表」或单行逗号分隔，统一走多行收集
        if key in ('aliases', 'searchAliases') and not val:
            multi_key = key
            multi_buf = []
            continue
        if val == '|' or val == '>':
            multi_key = key
            multi_buf = []
            continue
        # 去引号
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        fm[key] = val
    if multi_key is not None:
        fm[multi_key] = '\n'.join(multi_buf).strip()
    return fm, body


def load_catalog(catalog_path):
    """读取 wiki_catalog.json 的分类目录。

    返回:
      categories: [{id, name, order, entries:[{slug, display}]}]
      slug_to_category: {slug: category_id}
      slug_to_display: {slug: display_name_override}
    """
    with open(catalog_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    categories = []
    slug_to_category = {}
    slug_to_display = {}
    for order, cat in enumerate(data.get('categories', [])):
        cid = cat.get('id') or 'cat_' + re.sub(r'[^0-9A-Za-z\u4e00-\u9fa5]+', '_', cat.get('name', '')).strip('_')
        entries = []
        for e in cat.get('entries', []):
            slug = e.get('slug', '')
            display = e.get('display', slug)
            entries.append({'slug': slug, 'display': display})
            slug_to_category[slug] = cid
            slug_to_display[slug] = display
        categories.append({'id': cid, 'name': cat.get('name', ''), 'order': order, 'entries': entries})
    return categories, slug_to_category, slug_to_display


def extract_summary(body, limit=140):
    """摘取正文第一段有意义的纯文本作为摘要。"""
    # 去掉 frontmatter 后的内容，先按段落拆分
    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', body) if p.strip()]
    for para in paragraphs:
        # 跳过纯标题、纯分隔线、表格、列表占位
        if re.match(r'^(#{1,6}\s|\||---+|-{3,})', para):
            continue
        # 去掉 markdown 标记
        text = para
        text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
        text = re.sub(r'\*(.+?)\*', r'\1', text)
        text = re.sub(r'\[(.+?)\]\([^)]+\)', r'\1', text)
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        if not text:
            continue
        if len(text) > limit:
            text = text[:limit] + '…'
        return text
    return ''


ALIAS_HINT_PATTERNS = [
    r'[（(](?:又称|亦称|亦作|又名|简称|俗称|缩写|原名|别名|英文|英语)\s*[）)]?[:：]?\s*(.+?)[）)]',
    r'(?:又称|亦称|亦作|又名|简称|俗称|缩写|原名|别名|英文|英语)\s*[为叫称作：:]?\s*(.+?)[，。；,;]',
]
# "账号赋值"模式：抖音ID：**Sw天白** / 群聊中常写作**473wr** / 昵称**XXX** / 早期抖音账号名 **沙雕土星**
# 关键词后面允许「冒号/空格/空」再接一个（也可能带 @/# 等前缀的）粗体账号名。
META_KEY_WORDS = (
    '抖音ID', '抖音账号', '抖音昵称', '抖音号', 'B账号', 'B站ID', 'B站账号', 'B站昵称',
    '账号名', '账号', 'ID', 'id', '群昵称', '群号', '昵称', '早期抖音账号名', '早期账号名',
    '群聊中常写作', '群聊常写作', '现名', '又名', '原名', '亦称', '全称', '缩写', '简称',
    '英文', '英语', '官方',
)
META_ASSIGN_RE = re.compile(
    r'(?:' + '|'.join(re.escape(k) for k in sorted(META_KEY_WORDS, key=len, reverse=True)) + r')'
    r'\s*[:：]?\s*'
    r'(\*\*(.+?)\*\*)'
)


def collect_aliases(body, title):
    """精确抽取别名。

    只在首段定义句中识别「显式别名语义信号」，不兜底扫描任意粗体——
    原兜底分支把首段所有加粗（时间、概念、他人名字等）都当别名候选，
    误报远多于正确命中（如「首个引入恒星演化历程」「2024年7月中旬」「大Q」）。

    识别模式：
      1. 「又称 / 简称 / 缩写 / 英文…」等显式触发词 → 取后续粗体作为别名。
      2. 「账号赋值」模式：XX：**YY**（XX 为 META_KEY_WORDS 之一，如抖音ID、昵称…）→
         把 YY 当别名。用于补偿「（抖音ID：**Sw天白**）」这类元信息括号段——
         此前因括号含 META_HINT 关键词整段被跳过，导致可直接被读者搜索到的 ID 进不了搜索域。
    """
    aliases = []
    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', body) if p.strip()]
    first_para = ''
    for p in paragraphs:
        if not re.match(r'^(#{1,6}\s|\||---+)', p):
            first_para = p
            break
    if not first_para:
        return aliases

    # 1) 从「又称/简称…」片段内的粗体中提取（显式触发词）
    seed_spans = []
    for pat in ALIAS_HINT_PATTERNS:
        for m in re.finditer(pat, first_para):
            seed_spans.append(m.group(1))
    for span in seed_spans:
        for b in re.findall(r'\*\*(.+?)\*\*', span):
            if _is_valid_alias(b, title):
                aliases.append(b)

    # 2) 账号赋值型匹配（无视括号：无论在括号内还是正文里都提取）
    for m in META_ASSIGN_RE.finditer(first_para):
        b = m.group(2)
        if _is_valid_alias(b, title):
            aliases.append(b)

    return _dedup(aliases)[:5]


def _dedup(lst):
    seen = set()
    out = []
    for x in lst:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _parse_aliases(val):
    """解析 frontmatter aliases 字段：单行逗号/顿号/斜杠分隔，或多行「- xxx」列表。

    手动指定的别名不受自动抽取的严格规则限制（长度、字符集等），原样保留。
    """
    if not val:
        return []
    out = []
    for line in val.split('\n'):
        line = line.strip()
        if not line:
            continue
        if line.startswith('- '):
            line = line[2:].strip()
        for part in re.split(r'[,，、;；/]', line):
            part = part.strip().strip('"\'')
            if part and part not in out:
                out.append(part)
    return out


def _is_valid_alias(b, title):
    if not b or b == title:
        return False
    # 别名不应是标题的子串/超集：标题已包含该词，当作别名没有增量，
    # 还会让搜索命中错误条目（如「星球阁与星球圈的关系」误收「星球阁」）
    if b in title or title in b:
        return False
    if re.search(r'[\[\]\(\)]', b):
        return False
    # 别名不应含引号、括号、逗号等标点残片（之前会先 strip 这些再校验，
    # 导致 "\"（及行星球的本源概念" 被 strip 成 "及行星球的本源概念" 后误判通过）
    if re.search(r'["\'""''「」『』（）()【】《》〈〉，。、；：,;.!！？?]', b):
        return False
    b = b.strip()
    if not b or b == title:
        return False
    if len(b) < 2:
        return False
    if re.fullmatch(r'[0-9约〜~—－\-至年日月时分秒万百千万亿.%％]+', b):
        return False
    # 过滤明显是描述短语：含中文动词/形容词标志或含 "中" "群" "内" "等" 作尾缀的长片段
    if len(b) > 10:
        return False
    # 避免 "（抖音ID" / "（群内全称" / "亦作" 这类句式残留
    if re.fullmatch(r'[（(].{0,10}', b):
        return False
    if b in {'亦作', '又名', '又称', '简称', '缩写', '俗称', '原名'}:
        return False
    # 汉字/字母/数字/点/下划线/短横 组成才合格（必须至少有一个汉字或字母）
    if not re.fullmatch(r'[\u4e00-\u9fa5A-Za-z0-9·・._\-]+', b):
        return False
    if not re.search(r'[\u4e00-\u9fa5A-Za-z]', b):
        return False
    return True


def _strip_html(text):
    text = re.sub(r'<script[\s\S]*?</script>', ' ', text, flags=re.I)
    text = re.sub(r'<style[\s\S]*?</style>', ' ', text, flags=re.I)
    text = re.sub(r'<[^>]+>', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _plain_text(text, limit=2000):
    """把 markdown / html 正文压成检索用纯文本：去代码块与标记、压空白、截断。

    只给文章生成正文检索域（约 2000 字），避免把整站体积撑大。
    """
    text = re.sub(r'```[\s\S]*?```', ' ', text)
    text = re.sub(r'<script[\s\S]*?</script>', ' ', text, flags=re.I)
    text = re.sub(r'<style[\s\S]*?</style>', ' ', text, flags=re.I)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text)
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'^\s{0,3}#{1,6}\s*', '', text, flags=re.M)
    text = re.sub(r'^\s{0,3}(?:>\s*)+', '', text, flags=re.M)
    text = re.sub(r'^\s{0,3}[-*+]\s+', '', text, flags=re.M)
    text = re.sub(r'^\s*\|', '', text, flags=re.M)
    text = re.sub(r'[*_`~|]+', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:limit]


def scan_docs():
    """扫描 docs/ 下的 .md 与 .html，生成文章区条目。

    全部文章合并为一个分类（id=art），组别放在条目的 group 字段里，
    由前端在分类内部按 group 出小标题，侧栏不再拆成四行。
    返回 (articles, categories)；articles 中的 entry 与 wiki 条目同构。
    """
    articles = []
    if not os.path.isdir(DOCS_DIR):
        return articles, []
    files = sorted(os.listdir(DOCS_DIR))
    for fname in files:
        ext = os.path.splitext(fname)[1].lower()
        if ext not in ('.md', '.html'):
            continue
        slug = os.path.splitext(fname)[0]
        if slug in DOC_EXCLUDE:
            continue
        path = os.path.join(DOCS_DIR, fname)
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception:
            continue
        title, author, summary, text = '', '', '', ''
        if ext == '.md':
            fm, body = extract_frontmatter_and_body(content)
            title = fm.get('title') or slug
            author = fm.get('author', '')
            summary = fm.get('description', '') or extract_summary(body)
            text = _plain_text(body)
        else:
            m = re.search(r'<title[^>]*>([\s\S]*?)</title>', content, re.I)
            title = _strip_html(m.group(1)) if m else ''
            if not title:
                m = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', content, re.I)
                title = _strip_html(m.group(1)) if m else slug
            m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)', content, re.I)
            summary = m.group(1) if m else ''
            if not summary:
                m = re.search(r'<p[^>]*>([\s\S]*?)</p>', content, re.I)
                summary = _strip_html(m.group(1)) if m else ''
            text = _plain_text(content)
        if len(summary) > 140:
            summary = summary[:140] + '…'
        group = DOC_GROUPS.get(slug, '星球圈相关')
        if group not in DOC_GROUP_ORDER:
            group = '其他'
        url = f'/docs/{slug}.html' if ext == '.html' else f'/docs/{slug}'
        # 文章按文件名倒序以外的方式排序：交给前端按标题排，这里保持稳定顺序
        try:
            mtime = os.path.getmtime(path)
        except Exception:
            mtime = 0
        articles.append({
            'slug': slug,
            'title': title,
            'display': title,
            'category': 'art',
            'author': author,
            'summary': summary,
            # 正文纯文本：仅用于全文检索（前端 score 里作为弱域），不在卡片上展示
            'text': text,
            'aliases': [],
            'search_aliases': [],
            'mtime': mtime,
            'url': url,
            'kind': 'article',
            'group': group,
        })
    cats = [{'id': 'art', 'name': '文章区', 'order': 100, 'kind': 'article'}]
    return articles, cats


def build_external_site():
    """外站导航：按「站点 → 分区」写死标题、简介与外链，不抓取正文，合并成一个分类。"""
    entries = []
    for site in EXTERNAL_SITES:
        site_name = site.get('name', '')
        for section, links in site.get('sections', []):
            for title, desc, url in links:
                entries.append({
                    'slug': 'ext_' + str(len(entries)),
                    'title': title,
                    'display': title,
                    'category': EXTERNAL_SITE_ID,
                    'author': '',
                    'summary': desc,
                    'text': '',
                    'aliases': [],
                    'search_aliases': [],
                    'mtime': 0,
                    'url': url,
                    'kind': 'link',
                    'site': site_name,
                    'section': section,
                    'order': len(entries),
                })
    cat = {'id': EXTERNAL_SITE_ID, 'name': EXTERNAL_SITE_NAME, 'order': 200, 'kind': 'link'}
    return entries, cat


def scan_srap():
    """读取 srap/srap_catalog.json，生成首页可检索的 SRAP 索引条目。

    文件条目只收录文件名与说明；标题标记 title_only 的条目（如 [常]）只按文件名检索。
    已审核的索引名称单独成条，标题即原名，便于直接搜到具体文章/页面。
    """
    if not os.path.isfile(SRAP_CATALOG):
        return [], None
    try:
        with open(SRAP_CATALOG, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        return [], None
    entries = []
    for i, item in enumerate(data.get('files') or []):
        fid = item.get('id') or ('f%02d' % (i + 1))
        title = item.get('title') or item.get('file') or fid
        entries.append({
            'slug': 'srap_' + fid,
            'title': title,
            'display': title,
            'category': 'srap',
            'author': '',
            'summary': item.get('summary') or '',
            'text': '',
            'aliases': [],
            'search_aliases': [],
            'mtime': 0,
            'url': '/srap/#' + fid,
            'kind': 'srap',
            'level': item.get('level', ''),
            'date': item.get('date', ''),
            'srap_type': item.get('type', ''),
            'chapters': len(item.get('chapters') or []),
            'chapters_hidden': item.get('chapters_hidden') or 0,
            'title_only': bool(item.get('title_only')),
            'sensitive': bool(item.get('sensitive')),
        })
        # 索引名称单独成条：搜索可直达对应条目，链接锚到索引页对应行。
        # 标题只写原名，避免每条都重复文件名而把「星球阁」这类高频词刷屏。
        for ci, ch in enumerate(item.get('chapters') or []):
            entries.append({
                'slug': 'srap_%s_c%d' % (fid, ci + 1),
                'title': ch,
                'display': ch,
                'category': 'srap',
                'author': '',
                'summary': '《' + title + '》的 SRAP 索引',
                'text': '',
                'aliases': [],
                'search_aliases': [],
                'mtime': 0,
                'url': '/srap/#%s-c%d' % (fid, ci + 1),
                'kind': 'srap-chapter',
                'level': item.get('level', ''),
                'date': item.get('date', ''),
                'srap_type': '索引',
                'chapters': 0,
                'chapters_hidden': 0,
                'title_only': True,
                'sensitive': False,
                'parent': title,
            })
    cat = {'id': 'srap', 'name': 'SRAP 索引', 'order': 300, 'kind': 'srap',
           'collapsed': True}
    return entries, cat


def build_index():
    categories, slug_to_cat, slug_to_display = load_catalog(CATALOG_JSON)

    entries = []
    md_files = sorted([f for f in os.listdir(WIKI_DIR) if f.endswith('.md')])
    for fname in md_files:
        slug = re.sub(r'\.md$', '', fname)
        if slug in EXCLUDE_SLUGS:
            continue
        path = os.path.join(WIKI_DIR, fname)
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception:
            continue
        fm, body = extract_frontmatter_and_body(content)
        title = fm.get('title') or slug_to_display.get(slug) or slug
        author = fm.get('author', '')
        summary = extract_summary(body)
        display_name = slug_to_display.get(slug)
        # 别名来源：frontmatter 手动指定 + 正文自动抽取。
        # 不再把 display_name 当别名——display 本身已是 entries 的独立字段，
        # 前端搜索 buildSearchable 已覆盖它；若再把 display 塞进 aliases，
        # 像 wikiRule（display="Wiki编写规范"）这类条目会出现"别名=展示名"的冗余。
        aliases = _parse_aliases(fm.get('aliases', '')) + collect_aliases(body, title)
        # 若别名与最终展示名（display 优先，否则 title）相同则视为无效数据剔除
        shown_name = display_name or title
        aliases = [a for a in aliases if a != shown_name]
        aliases = _dedup(aliases)[:5]
        # searchAliases：只进入检索域、**不**在结果卡片里展示的别名。
        # 用于条目改名后让旧名仍可被搜到，同时不在页面与搜索结果中露出旧名。
        search_aliases = _parse_aliases(fm.get('searchAliases', ''))
        search_aliases = [a for a in search_aliases if a != shown_name and a not in aliases]
        search_aliases = _dedup(search_aliases)[:5]
        category = slug_to_cat.get(slug, '')
        # 使用条目文件 mtime（最近修改/新增时间，epoch 秒）作为"近期更新"的时间来源
        try:
            mtime = os.path.getmtime(path)
        except Exception:
            mtime = 0
        entries.append({
            'slug': slug,
            'title': title,
            'display': display_name or title,
            'category': category,
            'author': author,
            'summary': summary,
            'aliases': aliases,
            'search_aliases': search_aliases,
            'mtime': mtime,
            'url': f'/wiki/{slug}',
            'kind': 'wiki',
        })

    # 合并文章区（docs/）与外站导航，并打包为「元数据 + 分片」
    articles, art_cats = scan_docs()
    for c in art_cats:
        categories.append(c)
    external, ext_cat = build_external_site()
    categories.append(ext_cat)
    srap_entries, srap_cat = scan_srap()
    if srap_cat:
        categories.append(srap_cat)

    # 按 catalog 顺序排序 wiki 条目；文章按分组 + 标题排序；外链与 SRAP 索引排在最后
    rank = {}
    for cidx, cat in enumerate(categories):
        for eidx, e in enumerate(cat.get('entries') or []):
            rank[e['slug']] = (cidx, eidx)
    wiki_entries = [e for e in entries if e['kind'] == 'wiki']
    wiki_entries.sort(key=lambda x: rank.get(x['slug'], (9999, 9999)))
    articles.sort(key=lambda x: (DOC_GROUP_ORDER.index(x['group']), x['display']))
    entries = wiki_entries + articles + external + srap_entries

    # ---- 打包：每个分类一个分片，元数据只保留检索必需字段 ----
    cat_meta = []
    shards = {}
    for c in categories:
        items = [e for e in entries if e['category'] == c['id']]
        if not items:
            continue
        payload = json.dumps(
            {'id': c['id'], 'name': c['name'], 'entries': items},
            ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        ver = hashlib.sha1(payload).hexdigest()[:10]
        cid = c['id']
        cat_meta.append({
            'id': cid,
            'name': c['name'],
            'count': len(items),
            'kind': 'article' if cid == 'art'
                    else ('link' if cid == EXTERNAL_SITE_ID
                          else ('srap' if cid == 'srap' else 'wiki')),
            'file': f'index/{len(cat_meta)}.json',
            'v': ver,
            'collapsed': bool(c.get('collapsed')),
        })
        shards[f'index/{len(cat_meta) - 1}.json'] = payload

    # 元数据只放分类与计数：条目按分片加载，加载多少就能看到、检索到多少
    result = {
        'generated_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'category_order': [c['id'] for c in cat_meta],
        'categories': cat_meta,
        'counts': {
            'wiki': sum(1 for e in entries if e.get('kind') == 'wiki'),
            'article': sum(1 for e in entries if e.get('kind') == 'article'),
            'link': sum(1 for e in entries if e.get('kind') == 'link'),
            'srap': sum(1 for e in entries if e.get('kind') == 'srap'),
            'srap_chapter': sum(1 for e in entries if e.get('kind') == 'srap-chapter'),
            'total': len(entries),
        },
        'entries': [],
    }
    return result, shards


def main():
    data, shards = build_index()
    if '--dry' in sys.argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        print(f'\n[INFO] 共 {data["counts"]["total"]} 条'
              f'（wiki {data["counts"]["wiki"]} / 文章 {data["counts"]["article"]}'
              f' / 外站 {data["counts"]["link"]} / SRAP {data["counts"]["srap"]}'
              f'（含索引 {data["counts"]["srap_chapter"]}）），'
              f'{len(data["categories"])} 个分类，{len(shards)} 个分片')
        return

    # 1) 分片：每个分类一个文件，文件名带内容哈希版本，便于长缓存 + 更新即失效
    os.makedirs(OUT_DIR, exist_ok=True)
    # 清理旧分片（分类数量变化时避免残留）
    for old in os.listdir(OUT_DIR):
        if old.endswith('.json') and ('index/' + old) not in shards:
            os.remove(os.path.join(OUT_DIR, old))
    for rel, payload in shards.items():
        with open(os.path.join(WIKI_DIR, rel), 'wb') as f:
            f.write(payload)

    # 2) 元数据：分类清单 + 检索用的紧凑条目（不含摘要，体积最小）
    with open(OUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))

    # 3) 本地快照：仅在 file:// 直接打开时按需加载，HTTP 下不会请求
    full_entries = []
    for c in data['categories']:
        payload = shards.get(c['file'])
        if not payload:
            continue
        try:
            full_entries.extend(json.loads(payload.decode('utf-8')).get('entries', []))
        except Exception:
            continue
    snap = {
        'category_order': data['category_order'],
        'categories': {
            c['id']: {'name': c['name'], 'order': i}
            for i, c in enumerate(data['categories'])
        },
        'entries': full_entries,
    }
    snap_js = (
        '// 本地快照（自动生成，勿手改）：仅用于 file:// 直接打开时的降级数据源。\n'
        '// 通过 HTTP 访问时不会加载此文件。\n'
        '(function(){try{window.WIKI_INDEX_SNAPSHOT='
        + json.dumps(snap, ensure_ascii=False, separators=(',', ':'))
        + ';}catch(e){console.error("[index] snapshot parse failed",e);}})();\n'
    )
    snap_path = os.path.join(WIKI_DIR, 'wiki_index_full_snapshot.js')
    with open(snap_path, 'w', encoding='utf-8') as f:
        f.write(snap_js)

    meta_size = len(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    shard_sizes = sum(len(p) for p in shards.values())
    print(f'[OK] 已生成: {OUT_JSON}')
    print(f'     条目：wiki {data["counts"]["wiki"]} + 文章 {data["counts"]["article"]}'
          f' + 外站 {data["counts"]["link"]} + SRAP {data["counts"]["srap"]}'
          f'（另含 {data["counts"]["srap_chapter"]} 条索引）'
          f' = {data["counts"]["total"]}，分类 {len(data["categories"])} 个')
    print(f'     元数据 {meta_size}B / 分片 {len(shards)} 个共 {shard_sizes}B / 本地快照 {len(snap_js.encode("utf-8"))}B')


if __name__ == '__main__':
    main()
