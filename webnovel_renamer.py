# -*- coding: utf-8 -*-
"""
================================================================================
TXT网络小说文件名批量重命名工具 (Web Novel Batch Renamer) v2.0
================================================================================

【使用前必读】
--------------------------------------------------------------------------------
⚠️ 请先修改下方配置区域（约第99行）的 SOURCE_DIR 为您的实际文件夹路径
⚠️ 首次运行请保持 DRY_RUN = True（预览模式），确认无误后再改为 False 执行

【功能说明】
--------------------------------------------------------------------------------
1. 文件名重命名（可选）
2. 编码转换为UTF-8（可选，独立于文件名修改）
3. 扩展名统一为小写.txt（可选，独立于文件名修改）

【重命名规则】
--------------------------------------------------------------------------------
1. 实体版类（不含番外）：
   - 书名（实体版） - 作者名.txt
   - 多卷保留卷数：书名（实体版1-3） - 作者名.txt

2. 实体版+番外：
   - 书名（实体版+番外） - 作者名.txt

3. 含番外类（校对版/精校版+番外）：
   - 书名（全本+番外） - 作者名.txt

4. 含+后缀（续集、外卷、外篇、后记、第八卷等）：
   - 书名（全本+续集） - 作者名.txt

5. 校对版/精校版多卷（无番外）：
   - 书名（1-2部） - 作者名.txt
   - 书名（第一部） - 作者名.txt

6. 普通校对版/精校版（无特殊标记）：
   - 书名 - 作者名.txt

7. 非标准格式处理：
   - 接近标准格式（如多余空格）：自动处理，并在报告中单独列出
   - 完全非标准格式：不处理，在报告中列出

【重名处理】
--------------------------------------------------------------------------------
- 如果多个文件重命名后会产生相同文件名，这些文件都不会被修改
- 重名文件在报告最前面单独列出，供用户手动处理
- 绝不会删除任何文件

【格式规范】
--------------------------------------------------------------------------------
- 分隔符：" - "（空格+半角减号+空格）
- 括号：全角（）
- 扩展名：统一小写 .txt
- 作者名：清理多余空格

【生成报告】
--------------------------------------------------------------------------------
- 报告文件名以"!"开头，确保在文件名排序时显示在最前面
- 报告顺序：重名警告 → 统计概览 → 需手动处理 → 已自动修复 → 已符合格式 → 其他分类

【Calibre导入正则表达式】
--------------------------------------------------------------------------------
推荐正则（书名在前，作者在后）：
  (?P<title>.+) - (?P<author>.+)

其他常用正则示例：

1. 作者名在前的格式（如：梦入神机 - 龙蛇演义.txt）
   (?P<author>.+) - (?P<title>.+)

2. 使用下划线分隔（如：龙蛇演义_梦入神机.txt）
   (?P<title>.+)_(?P<author>.+)

3. 作者名在方括号中（如：龙蛇演义[梦入神机].txt）
   (?P<title>.+)\\[(?P<author>.+)\\]

4. 仅提取书名（如：龙蛇演义.txt）
   (?P<title>.+)

5. 忽略括号内版本信息，只取纯书名
   (?P<title>[^（]+)（.+?）\s*-\s*(?P<author>.+)

设置位置：Calibre → 首选项 → 导入/导出 → 添加书籍 → 从文件名获取元数据的正则表达式

================================================================================
"""

import os
import re
from pathlib import Path
from datetime import datetime
from collections import Counter

# ============================================================
# 配置区域 ⚠️ 请修改此处
# ============================================================
# 源文件夹路径（请修改为您的实际路径）
SOURCE_DIR = r"D:\小说\待整理"

# 运行模式
# True  = 预览模式（仅生成报告，不实际修改）
# False = 执行模式（实际执行修改操作）
DRY_RUN = True

# 功能开关（独立控制）
RENAME_FILES = True          # 是否重命名文件
CONVERT_TO_UTF8 = True       # 是否将编码转换为UTF-8（需要安装chardet: pip install chardet）
LOWERCASE_EXTENSION = True   # 是否将扩展名统一为小写.txt

# ============================================================
# 正则表达式
# ============================================================
# 标准格式：《书名》（来源）作者：作者名.txt
STANDARD_PATTERN = re.compile(r'^《(.+?)》（(.+?)）作者[：:]\s*(.+?)\.(txt|TXT)$')

# 接近标准格式（有空格等小问题）：《书名》（来源） 作者：作者名.txt
NEAR_STANDARD_PATTERN = re.compile(r'^《(.+?)》（(.+?)）\s+作者[：:]\s*(.+?)\.(txt|TXT)$')

# 目标格式（已符合要求）：书名 - 作者名.txt 或 书名（xxx） - 作者名.txt
TARGET_PATTERN = re.compile(r'^(.+?)(?:（.+?）)?\s+-\s+(.+?)\.(txt|TXT)$')

# ============================================================
# 来源分类规则
# ============================================================
SHITI_KEYWORDS = ['实体版', '实体书', '实体封面', '实体新修版', '实体1-', '实体版1-', '实体版三', '实体版5册', '实体版10册', '实体版2册']
SHITI_VOLUME_PATTERN = re.compile(r'实体[版书]?(1-\d+部|1-\d+卷|1-\d+册|1-\d+|三册|三部|[一二三四五六七八九十]+册|\d+册)')
FANWAI_KEYWORD = '番外'
PLUS_SUFFIX_PATTERN = re.compile(r'\+(.+)$')
JIAODUI_VOLUME_PATTERN = re.compile(r'(校对版?|精校版?|整理校对版?)(1-\d+卷|1-\d+|第[一二三四五六七八九十]+部).*全本')


def detect_encoding(file_path):
    """检测文件编码"""
    try:
        import chardet
        with open(file_path, 'rb') as f:
            raw = f.read(10000)
            result = chardet.detect(raw)
            return result.get('encoding', 'unknown'), result.get('confidence', 0)
    except:
        return 'unknown', 0


def convert_to_utf8(file_path, original_encoding):
    """将文件转换为UTF-8编码"""
    try:
        # 读取原文件
        with open(file_path, 'rb') as f:
            content = f.read()
        
        # 尝试解码
        decoded = None
        encodings_to_try = [original_encoding, 'gb2312', 'gbk', 'gb18030', 'utf-8', 'utf-16']
        
        for enc in encodings_to_try:
            if enc:
                try:
                    decoded = content.decode(enc)
                    break
                except:
                    continue
        
        if decoded is None:
            return False, "无法解码文件"
        
        # 写入UTF-8
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(decoded)
        
        return True, "转换成功"
    except Exception as e:
        return False, str(e)


def classify_source(source):
    """分类来源类型"""
    source_clean = source.strip()
    is_shiti = any(kw in source_clean for kw in SHITI_KEYWORDS)
    has_fanwai = FANWAI_KEYWORD in source_clean
    
    if is_shiti and has_fanwai:
        vol_match = SHITI_VOLUME_PATTERN.search(source_clean)
        if vol_match:
            return ('shiti_fanwai', f'实体版{vol_match.group(1)}+番外')
        return ('shiti_fanwai', '实体版+番外')
    
    if is_shiti:
        vol_match = SHITI_VOLUME_PATTERN.search(source_clean)
        if vol_match:
            return ('shiti', f'实体版{vol_match.group(1)}')
        return ('shiti', '实体版')
    
    if has_fanwai:
        return ('fanwai', '全本+番外')
    
    plus_match = PLUS_SUFFIX_PATTERN.search(source_clean)
    if plus_match:
        suffix = plus_match.group(1)
        if suffix != '番外':
            return ('plus_suffix', f'全本+{suffix}')
    
    vol_match = JIAODUI_VOLUME_PATTERN.match(source_clean)
    if vol_match:
        vol_info = vol_match.group(2)
        if vol_info.startswith('第'):
            return ('volume', vol_info)
        elif '卷' in vol_info:
            return ('volume', vol_info)
        else:
            return ('volume', f'{vol_info}部')
    
    if re.search(r'1-\d+全本', source_clean):
        match = re.search(r'(1-\d+)全本', source_clean)
        if match:
            return ('volume', f'{match.group(1)}部')
    
    normal_sources = [
        '校对版全本', '精校版全本', '校对全本', '校对版', '精校版',
        '校对版全文', '校对版全部', '校对办全本', '校对把全本', 
        '校对版版全本', '整理校对版全本'
    ]
    if source_clean.strip() in normal_sources or source_clean.strip().replace(' ', '') in [s.replace(' ', '') for s in normal_sources]:
        return ('normal', None)
    
    return ('other', source_clean)


def generate_new_filename(book_name, author, category, label):
    """生成新文件名"""
    author_clean = author.strip()
    book_clean = book_name.strip()
    
    if category == 'other':
        return None
    
    if label:
        return f'{book_clean}（{label}） - {author_clean}.txt'
    else:
        return f'{book_clean} - {author_clean}.txt'


def analyze_files(source_dir, check_encoding=False):
    """分析所有文件，检测重名"""
    
    results = {
        'duplicate': [],        # 重名文件（不修改）
        'already_ok': [],       # 已符合目标格式（不需要修改）
        'shiti': [],
        'shiti_fanwai': [],
        'fanwai': [],
        'plus_suffix': [],
        'volume': [],
        'normal': [],
        'other': [],
        'irregular_fixed': [],  # 非标准但已处理
        'irregular': [],        # 非标准需手动
        'encoding_info': [],    # 编码信息
        'errors': [],
        'success': [],
    }
    
    source_path = Path(source_dir)
    # Windows文件系统大小写不敏感，用iterdir避免重复
    files = [f for f in source_path.iterdir() if f.suffix.lower() == '.txt']
    
    total_files = len(files)
    print(f"找到 {total_files} 个txt文件")
    print("=" * 60)
    
    # 第一遍：收集所有文件信息和目标文件名
    all_records = []
    target_names = []  # 存储所有目标文件名（小写，用于比较）
    
    for i, file_path in enumerate(files):
        # 进度提示（每500个文件显示一次）
        if (i + 1) % 500 == 0 or i == 0:
            print(f"  分析中... {i + 1}/{total_files} ({(i+1)*100//total_files}%)")
        
        filename = file_path.name
        
        # 跳过报告文件
        if filename.startswith('!'):
            continue
        
        # 检查扩展名
        ext = file_path.suffix
        needs_ext_fix = ext == '.TXT'
        
        record = {
            'original': filename,
            'path': file_path,
            'encoding': None,  # 延迟检测
            'encoding_confidence': 0,
            'is_utf8': None,
            'needs_ext_fix': needs_ext_fix,
            'new_filename': None,
            'category': None,
            'is_near_standard': False,
            'already_ok': False,
        }
        
        # 检查是否已符合目标格式
        target_match = TARGET_PATTERN.match(filename)
        if target_match:
            record['already_ok'] = True
            record['new_filename'] = filename.lower() if needs_ext_fix else filename
            record['category'] = 'already_ok'
            all_records.append(record)
            target_names.append(record['new_filename'].lower())
            continue
        
        # 尝试匹配标准格式
        match = STANDARD_PATTERN.match(filename)
        is_near_standard = False
        
        if not match:
            match = NEAR_STANDARD_PATTERN.match(filename)
            if match:
                is_near_standard = True
        
        if not match:
            record['category'] = 'irregular'
            all_records.append(record)
            continue
        
        book_name = match.group(1)
        source = match.group(2)
        author = match.group(3)
        
        category, label = classify_source(source)
        new_filename = generate_new_filename(book_name, author, category, label)
        
        record['book'] = book_name
        record['source'] = source
        record['author'] = author
        record['category'] = category
        record['label'] = label
        record['new_filename'] = new_filename
        record['is_near_standard'] = is_near_standard
        
        all_records.append(record)
        if new_filename:
            target_names.append(new_filename.lower())
    
    print(f"  分析完成！共 {len(all_records)} 个文件")
    
    # 第二遍：检测重名
    print("  检测重名...")
    target_counter = Counter(target_names)
    duplicate_names = {name for name, count in target_counter.items() if count > 1}
    
    # 第三遍：分类
    print("  分类中...")
    for record in all_records:
        new_fn = record.get('new_filename')
        category = record.get('category')
        
        # 检查是否重名
        if new_fn and new_fn.lower() in duplicate_names:
            record['duplicate_target'] = new_fn
            results['duplicate'].append(record)
            continue
        
        # 已符合格式
        if record.get('already_ok'):
            results['already_ok'].append(record)
            continue
        
        # 非标准格式
        if category == 'irregular':
            results['irregular'].append(record)
            continue
        
        # 其他不处理
        if category == 'other':
            results['other'].append(record)
            continue
        
        # 正常分类
        results[category].append(record)
        
        # 如果是接近标准格式，同时记录
        if record.get('is_near_standard') and new_fn:
            results['irregular_fixed'].append(record)
    
    print("  分类完成！")
    return results, duplicate_names


def execute_changes(results, source_dir, dry_run=True, rename=True, convert_utf8=True, fix_ext=True):
    """执行修改操作"""
    
    source_path = Path(source_dir)
    
    # 收集所有需要处理的文件
    all_to_process = []
    for category in ['shiti', 'shiti_fanwai', 'fanwai', 'plus_suffix', 'volume', 'normal', 'already_ok']:
        all_to_process.extend(results[category])
    
    total = len(all_to_process)
    print(f"  需要处理 {total} 个文件")
    
    for i, record in enumerate(all_to_process):
        # 进度提示
        if (i + 1) % 200 == 0 or i == 0:
            print(f"  处理中... {i + 1}/{total} ({(i+1)*100//total}%)")
        
        file_path = record['path']
        new_filename = record.get('new_filename')
        
        if dry_run:
            continue
        
        try:
            current_path = file_path
            
            # 1. 编码转换（独立操作）
            if convert_utf8:
                # 延迟检测编码
                encoding, confidence = detect_encoding(current_path)
                is_utf8 = encoding and encoding.lower() in ['utf-8', 'ascii']
                
                if not is_utf8:
                    success, msg = convert_to_utf8(current_path, encoding)
                    if not success:
                        results['errors'].append({
                            'original': record['original'],
                            'operation': '编码转换',
                            'reason': msg
                        })
            
            # 2. 重命名（包括扩展名修复）
            if rename and new_filename and new_filename != record['original']:
                new_path = current_path.parent / new_filename
                if new_path.exists() and new_path != current_path:
                    results['errors'].append({
                        'original': record['original'],
                        'operation': '重命名',
                        'reason': '目标文件已存在'
                    })
                else:
                    current_path.rename(new_path)
                    record['path'] = new_path
                    current_path = new_path
                    results['success'].append(record)
            
            # 3. 仅修复扩展名（如果不重命名但需要修复扩展名）
            elif fix_ext and record.get('needs_ext_fix') and not rename:
                new_name = record['original'][:-4] + '.txt'
                new_path = current_path.parent / new_name
                if not new_path.exists():
                    current_path.rename(new_path)
                    
        except Exception as e:
            results['errors'].append({
                'original': record['original'],
                'operation': '未知',
                'reason': str(e)
            })
    
    if not dry_run:
        print(f"  处理完成！")
    
    return results


def print_report(results, duplicate_names, dry_run=True):
    """打印报告"""
    
    mode = "【预览模式】" if dry_run else "【执行模式】"
    print(f"\n{'=' * 60}")
    print(f"重命名报告 {mode}")
    print(f"{'=' * 60}")
    
    # ========== 重名警告（最前面）==========
    if results['duplicate']:
        print(f"\n{'!' * 60}")
        print(f"【⚠️ 重名警告】共 {len(results['duplicate'])} 个文件")
        print(f"以下文件重命名后会产生相同文件名，全部跳过不修改！")
        print(f"{'!' * 60}")
        
        # 按目标文件名分组显示
        by_target = {}
        for r in results['duplicate']:
            target = r.get('duplicate_target', 'unknown')
            if target not in by_target:
                by_target[target] = []
            by_target[target].append(r['original'])
        
        for target, originals in by_target.items():
            print(f"\n  目标文件名: {target}")
            print(f"  涉及 {len(originals)} 个源文件:")
            for orig in originals:
                print(f"    - {orig}")
        print()
    
    # ========== 统计概览 ==========
    total_process = sum(len(results[k]) for k in ['shiti', 'shiti_fanwai', 'fanwai', 'plus_suffix', 'volume', 'normal'])
    
    print(f"\n【统计概览】")
    print(f"  重名文件（跳过）    : {len(results['duplicate'])} 本")
    print(f"  已符合格式（跳过）  : {len(results['already_ok'])} 本")
    print(f"  ─────────────────────────────")
    print(f"  实体版              : {len(results['shiti'])} 本")
    print(f"  实体版+番外         : {len(results['shiti_fanwai'])} 本")
    print(f"  全本+番外           : {len(results['fanwai'])} 本")
    print(f"  全本+其他后缀       : {len(results['plus_suffix'])} 本")
    print(f"  多卷/部             : {len(results['volume'])} 本")
    print(f"  普通校对版/精校版   : {len(results['normal'])} 本")
    print(f"  ─────────────────────────────")
    print(f"  将处理              : {total_process} 本")
    print(f"  暂不处理（其他）    : {len(results['other'])} 本")
    print(f"  非标准但已处理      : {len(results['irregular_fixed'])} 本")
    print(f"  非标准需手动处理    : {len(results['irregular'])} 本")
    
    # ========== 非标准格式 - 需手动处理 ==========
    if results['irregular']:
        print(f"\n{'─' * 60}")
        print(f"【⚠️ 非标准格式 - 需手动处理】共 {len(results['irregular'])} 本")
        print(f"{'─' * 60}")
        for r in results['irregular']:
            print(f"  {r['original']}")
        print()
    
    # ========== 非标准格式 - 已自动处理 ==========
    if results['irregular_fixed']:
        print(f"\n{'─' * 60}")
        print(f"【📝 非标准格式 - 已自动处理】共 {len(results['irregular_fixed'])} 本")
        print(f"说明：这些文件原格式有问题（如多余空格），已按规则处理")
        print(f"{'─' * 60}")
        for r in results['irregular_fixed']:
            print(f"  {r['original']}")
            print(f"  → {r['new_filename']}")
            print()
    
    # ========== 已符合格式 ==========
    if results['already_ok']:
        print(f"\n{'─' * 60}")
        print(f"【✅ 已符合目标格式 - 无需修改文件名】共 {len(results['already_ok'])} 本")
        print(f"{'─' * 60}")
        for r in results['already_ok'][:5]:
            print(f"  {r['original']}")
        if len(results['already_ok']) > 5:
            print(f"  ... 等共 {len(results['already_ok'])} 本")
        print()
    
    # ========== 正常分类详情 ==========
    for cat, cat_name in [
        ('shiti', '实体版'),
        ('shiti_fanwai', '实体版+番外'),
        ('fanwai', '全本+番外'),
        ('plus_suffix', '全本+其他后缀'),
        ('volume', '多卷/部'),
    ]:
        if results[cat]:
            print(f"\n{'─' * 60}")
            print(f"【{cat_name}】共 {len(results[cat])} 本")
            print(f"{'─' * 60}")
            for r in results[cat][:10]:
                print(f"  {r['original']}")
                print(f"  → {r['new_filename']}")
                print()
            if len(results[cat]) > 10:
                print(f"  ... 等共 {len(results[cat])} 本")
    
    # 普通校对版只显示示例
    if results['normal']:
        print(f"\n{'─' * 60}")
        print(f"【普通校对版/精校版】共 {len(results['normal'])} 本（显示前5个示例）")
        print(f"{'─' * 60}")
        for r in results['normal'][:5]:
            print(f"  {r['original']}")
            print(f"  → {r['new_filename']}")
            print()
        if len(results['normal']) > 5:
            print(f"  ... 等共 {len(results['normal'])} 本")
    
    # 暂不处理
    if results['other']:
        print(f"\n{'─' * 60}")
        print(f"【暂不处理 - 其他变体】共 {len(results['other'])} 本")
        print(f"{'─' * 60}")
        for r in results['other']:
            print(f"  {r['original']}")
            print(f"  来源: {r.get('source', '未知')}")
            print()
    
    # 错误
    if results['errors']:
        print(f"\n{'─' * 60}")
        print(f"【❌ 处理错误】共 {len(results['errors'])} 个")
        print(f"{'─' * 60}")
        for r in results['errors']:
            print(f"  {r['original']}")
            print(f"  操作: {r['operation']}")
            print(f"  原因: {r['reason']}")
            print()
    
    if not dry_run:
        print(f"\n【执行结果】")
        print(f"  成功: {len(results['success'])} 本")
        print(f"  失败: {len(results['errors'])} 个")


def save_report(results, duplicate_names, source_dir, dry_run=True):
    """保存报告到源文件夹"""
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    mode_str = "预览" if dry_run else "执行"
    report_filename = f"!重命名报告_{mode_str}_{timestamp}.txt"
    output_path = os.path.join(source_dir, report_filename)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("TXT网络小说文件名批量重命名报告\n")
        f.write("=" * 80 + "\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"运行模式: {mode_str}模式\n")
        f.write(f"源文件夹: {source_dir}\n")
        f.write(f"功能开关: 重命名={RENAME_FILES}, UTF-8转换={CONVERT_TO_UTF8}, 扩展名小写={LOWERCASE_EXTENSION}\n")
        f.write("\n")
        
        # ========== 重名警告 ==========
        if results['duplicate']:
            f.write("!" * 80 + "\n")
            f.write(f"【⚠️ 重名警告】共 {len(results['duplicate'])} 个文件\n")
            f.write("以下文件重命名后会产生相同文件名，全部跳过不修改！\n")
            f.write("!" * 80 + "\n\n")
            
            by_target = {}
            for r in results['duplicate']:
                target = r.get('duplicate_target', 'unknown')
                if target not in by_target:
                    by_target[target] = []
                by_target[target].append(r['original'])
            
            for target, originals in by_target.items():
                f.write(f"目标文件名: {target}\n")
                f.write(f"涉及 {len(originals)} 个源文件:\n")
                for orig in originals:
                    f.write(f"  - {orig}\n")
                f.write("\n")
        
        # ========== 统计概览 ==========
        total_process = sum(len(results[k]) for k in ['shiti', 'shiti_fanwai', 'fanwai', 'plus_suffix', 'volume', 'normal'])
        f.write("\n【统计概览】\n")
        f.write("-" * 40 + "\n")
        f.write(f"  重名文件（跳过）    : {len(results['duplicate'])} 本\n")
        f.write(f"  已符合格式（跳过）  : {len(results['already_ok'])} 本\n")
        f.write(f"  ─────────────────────────────\n")
        f.write(f"  实体版              : {len(results['shiti'])} 本\n")
        f.write(f"  实体版+番外         : {len(results['shiti_fanwai'])} 本\n")
        f.write(f"  全本+番外           : {len(results['fanwai'])} 本\n")
        f.write(f"  全本+其他后缀       : {len(results['plus_suffix'])} 本\n")
        f.write(f"  多卷/部             : {len(results['volume'])} 本\n")
        f.write(f"  普通校对版/精校版   : {len(results['normal'])} 本\n")
        f.write(f"  ─────────────────────────────\n")
        f.write(f"  将处理              : {total_process} 本\n")
        f.write(f"  暂不处理（其他）    : {len(results['other'])} 本\n")
        f.write(f"  非标准但已处理      : {len(results['irregular_fixed'])} 本\n")
        f.write(f"  非标准需手动处理    : {len(results['irregular'])} 本\n")
        f.write("\n")
        
        # Calibre正则
        f.write("【Calibre导入正则表达式】\n")
        f.write("-" * 40 + "\n")
        f.write("推荐：(?P<title>.+) - (?P<author>.+)\n\n")
        
        # ========== 非标准格式 - 需手动处理 ==========
        if results['irregular']:
            f.write(f"\n{'=' * 80}\n")
            f.write(f"【⚠️ 非标准格式 - 需手动处理】共 {len(results['irregular'])} 本\n")
            f.write("=" * 80 + "\n")
            for r in results['irregular']:
                f.write(f"{r['original']}\n")
            f.write("\n")
        
        # ========== 非标准格式 - 已自动处理 ==========
        if results['irregular_fixed']:
            f.write(f"\n{'=' * 80}\n")
            f.write(f"【📝 非标准格式 - 已自动处理】共 {len(results['irregular_fixed'])} 本\n")
            f.write("说明：这些文件原格式有问题（如多余空格），已按规则处理\n")
            f.write("=" * 80 + "\n")
            for r in results['irregular_fixed']:
                f.write(f"原: {r['original']}\n")
                f.write(f"新: {r['new_filename']}\n\n")
        
        # ========== 已符合格式 ==========
        if results['already_ok']:
            f.write(f"\n{'=' * 80}\n")
            f.write(f"【✅ 已符合目标格式 - 无需修改文件名】共 {len(results['already_ok'])} 本\n")
            f.write("=" * 80 + "\n")
            for r in results['already_ok']:
                f.write(f"{r['original']}\n")
            f.write("\n")
        
        # ========== 正常分类详情 ==========
        for cat, cat_name in [
            ('shiti', '实体版'),
            ('shiti_fanwai', '实体版+番外'),
            ('fanwai', '全本+番外'),
            ('plus_suffix', '全本+其他后缀'),
            ('volume', '多卷/部'),
            ('normal', '普通校对版/精校版'),
        ]:
            if results[cat]:
                f.write(f"\n{'=' * 80}\n")
                f.write(f"【{cat_name}】共 {len(results[cat])} 本\n")
                f.write("=" * 80 + "\n")
                for r in results[cat]:
                    f.write(f"原: {r['original']}\n")
                    f.write(f"新: {r['new_filename']}\n\n")
        
        # 暂不处理
        if results['other']:
            f.write(f"\n{'=' * 80}\n")
            f.write(f"【暂不处理 - 其他变体】共 {len(results['other'])} 本\n")
            f.write("=" * 80 + "\n")
            for r in results['other']:
                f.write(f"文件: {r['original']}\n")
                f.write(f"来源: {r.get('source', '未知')}\n\n")
        
        # 错误
        if results['errors']:
            f.write(f"\n{'=' * 80}\n")
            f.write(f"【❌ 处理错误】共 {len(results['errors'])} 个\n")
            f.write("=" * 80 + "\n")
            for r in results['errors']:
                f.write(f"文件: {r['original']}\n")
                f.write(f"操作: {r['operation']}\n")
                f.write(f"原因: {r['reason']}\n\n")
    
    print(f"\n📄 报告已保存: {output_path}")
    return output_path


# ============================================================
# 主程序
# ============================================================
if __name__ == "__main__":
    print("=" * 60)
    print("TXT网络小说文件名批量重命名工具 v2.0")
    print("Web Novel Batch Renamer")
    print("=" * 60)
    print(f"\n📁 源文件夹: {SOURCE_DIR}")
    print(f"🔧 运行模式: {'预览模式' if DRY_RUN else '⚠️ 执行模式'}")
    print(f"\n功能开关:")
    print(f"  - 重命名文件: {'是' if RENAME_FILES else '否'}")
    print(f"  - 转换UTF-8:  {'是' if CONVERT_TO_UTF8 else '否'}")
    print(f"  - 扩展名小写: {'是' if LOWERCASE_EXTENSION else '否'}")
    
    # 检查路径
    if not os.path.exists(SOURCE_DIR):
        print(f"\n❌ 错误：文件夹不存在！")
        print(f"   请修改脚本第99行的 SOURCE_DIR 为正确路径")
        exit(1)
    
    # 检查chardet
    try:
        import chardet
    except ImportError:
        print("\n⚠️ 警告：未安装chardet库，编码检测功能不可用")
        print("   安装命令：pip install chardet")
        if CONVERT_TO_UTF8:
            print("   已自动关闭UTF-8转换功能")
            CONVERT_TO_UTF8 = False
    
    if not DRY_RUN:
        print("\n" + "!" * 60)
        print("⚠️  即将执行实际修改操作！")
        print("    - 文件名将被修改")
        if CONVERT_TO_UTF8:
            print("    - 文件编码将被转换为UTF-8")
        print("    - 此操作不可撤销！")
        print("!" * 60)
        confirm = input("\n是否继续？(输入 yes 确认): ")
        if confirm.lower() != 'yes':
            print("已取消操作")
            exit()
    
    # 分析文件
    print("\n正在分析文件...")
    results, duplicate_names = analyze_files(SOURCE_DIR)
    
    # 执行修改
    if not DRY_RUN:
        print("\n正在执行修改...")
        results = execute_changes(
            results, SOURCE_DIR, 
            dry_run=False,
            rename=RENAME_FILES,
            convert_utf8=CONVERT_TO_UTF8,
            fix_ext=LOWERCASE_EXTENSION
        )
    
    # 打印报告
    print_report(results, duplicate_names, dry_run=DRY_RUN)
    
    # 保存报告
    save_report(results, duplicate_names, SOURCE_DIR, dry_run=DRY_RUN)
    
    print("\n" + "=" * 60)
    print("操作完成！")
    print("=" * 60)
