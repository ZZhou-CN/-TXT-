# -*- coding: utf-8 -*-
"""
================================================================================
TXT小说整理工具
================================================================================
功能：编码转换 + 水印清除 + 文件名重命名

使用方法：
  1. 双击运行：批量处理整个文件夹
  2. 拖拽文件到exe：单文件测试模式

首次运行会自动生成 config.ini 配置文件
================================================================================
"""

import os
import sys
import re
import configparser
from pathlib import Path
from datetime import datetime


# ============================================================
# 默认配置
# ============================================================

DEFAULT_CONFIG = """[路径设置]
# 源文件夹路径（必填）
源文件夹 = 

# 目标文件夹路径（留空则在源文件夹中直接修改）
目标文件夹 = 

[功能选择]
# 1 = 完整处理（转换编码 + 清除水印 + 重命名）
# 2 = 仅清除水印（转换编码 + 清除水印）
# 3 = 仅重命名（转换编码 + 重命名）
功能 = 1

# 是否转换UTF8编码（0=否, 1=是）
# 默认开启，所有功能都会执行此步骤
转换编码 = 1

[水印设置]
# 多个关键词用逗号分隔
关键词 = 知轩藏书,星舞藏书

# 分隔线最少等号数量
分隔线等号数 = 5

[重命名设置]
# 文件名格式：
# 1 = 书名 - 作者.txt
# 2 = 作者 - 书名.txt
# 3 = 书名_作者.txt
# 4 = 作者_书名.txt
# 5 = 书名(作者).txt
# 6 = [作者]书名.txt
# 7 = 书名[作者].txt
文件名格式 = 1

[报告设置]
# 未发现水印的文件最多展示数量（展示首尾10行）
未发现水印展示数量 = 200

# 报告最大行数
最大行数 = 5000
"""


# ============================================================
# 报告写入器
# ============================================================

class ReportWriter:
    """报告写入器，支持行数限制"""
    
    def __init__(self, file_handle, max_lines=5000):
        self.file = file_handle
        self.max_lines = max_lines
        self.line_count = 0
        self.truncated = False
    
    def write(self, text):
        if self.truncated:
            return
        
        new_lines = text.count('\n')
        
        if self.line_count + new_lines > self.max_lines:
            self.truncated = True
            self.file.write("\n" + "=" * 80 + "\n")
            self.file.write(f"[报告已截断] 超过 {self.max_lines} 行限制\n")
            self.file.write("如需查看完整内容，请增大配置中的 最大行数 值\n")
            self.file.write("=" * 80 + "\n")
            return
        
        self.file.write(text)
        self.line_count += new_lines


# ============================================================
# 编码检测与转换
# ============================================================

def detect_encoding(raw_data):
    """检测文件编码"""
    try:
        import chardet
        result = chardet.detect(raw_data[:20000])
        encoding = result.get('encoding', 'utf-8')
        if encoding and encoding.lower() in ['gb2312', 'gbk', 'gb18030']:
            return 'gb18030'
        return encoding or 'utf-8'
    except ImportError:
        return 'gb18030'


def read_file(filepath):
    """读取文件，返回 (内容, 原编码, 是否有BOM)"""
    with open(filepath, 'rb') as f:
        raw = f.read()
    
    has_bom = raw.startswith(b'\xef\xbb\xbf')
    if has_bom:
        raw = raw[3:]
    
    encoding = detect_encoding(raw)
    
    try:
        content = raw.decode(encoding)
    except:
        try:
            content = raw.decode('gb18030')
            encoding = 'gb18030'
        except:
            content = raw.decode('utf-8', errors='ignore')
            encoding = 'utf-8'
    
    return content, encoding, has_bom


# ============================================================
# 水印检测与清除
# ============================================================

def find_watermark(lines, start, end, keywords, min_separator):
    """在指定行范围内查找水印"""
    i = max(0, start)
    limit = min(end, len(lines))
    
    while i < limit - 2:
        line1 = lines[i].strip()
        
        if line1.count('=') >= min_separator:
            j = i + 1
            while j < limit and lines[j].strip() == '':
                j += 1
            
            if j < limit:
                line2 = lines[j].strip()
                has_keyword = any(kw in line2 for kw in keywords)
                
                if has_keyword:
                    k = j + 1
                    while k < limit and lines[k].strip() == '':
                        k += 1
                    
                    if k < limit:
                        line3 = lines[k].strip()
                        if line3.count('=') >= min_separator:
                            return (i, k + 1)
        i += 1
    
    return None


def clean_watermark(content, keywords, min_separator):
    """清除水印，返回 (新内容, 是否清除开头, 是否清除结尾)"""
    
    # 统一换行符
    content = content.replace('\r\r\n', '\n').replace('\r\n', '\n').replace('\r', '\n')
    
    # 删除空字符
    content = content.replace('\x00', '')
    
    lines = content.split('\n')
    total = len(lines)
    
    head_removed = False
    tail_removed = False
    
    # 检测开头水印（前10行）
    head_mark = find_watermark(lines, 0, min(10, total), keywords, min_separator)
    if head_mark:
        lines = lines[head_mark[1]:]
        head_removed = True
        total = len(lines)
    
    # 检测结尾水印（后10行）
    tail_mark = find_watermark(lines, max(0, total - 10), total, keywords, min_separator)
    if tail_mark:
        lines = lines[:tail_mark[0]]
        tail_removed = True
    
    # 清理首尾空行
    while lines and lines[0].strip() == '':
        lines.pop(0)
    while lines and lines[-1].strip() == '':
        lines.pop()
    
    # 清理首尾行的行尾空格
    if lines:
        lines[0] = lines[0].rstrip()
        if len(lines) > 1:
            lines[-1] = lines[-1].rstrip()
    
    return '\n'.join(lines), head_removed, tail_removed


# ============================================================
# 文件名处理
# ============================================================

# 标准格式正则
STANDARD_PATTERN = re.compile(r'^《(.+?)》（(.+?)）作者[：:]\s*(.+?)\.txt$', re.IGNORECASE)
NEAR_STANDARD_PATTERN = re.compile(r'^《(.+?)》（(.+?)）\s+作者[：:]\s*(.+?)\.txt$', re.IGNORECASE)

# 目标格式（已符合要求）- 更严格的匹配
# 格式1: 书名 - 作者.txt 或 书名（xxx） - 作者.txt
# 格式3: 书名_作者.txt 或 书名（xxx）_作者.txt
TARGET_PATTERNS = [
    re.compile(r'^[^《》]+(?:（[^）]+）)? - [^-]+\.txt$', re.IGNORECASE),  # 格式1,2
    re.compile(r'^[^《》]+(?:（[^）]+）)?_[^_]+\.txt$', re.IGNORECASE),     # 格式3,4
    re.compile(r'^[^《》]+(?:（[^）]+）)?\([^)]+\)\.txt$', re.IGNORECASE),  # 格式5
    re.compile(r'^\[[^\]]+\][^[\]]+\.txt$', re.IGNORECASE),                # 格式6
    re.compile(r'^[^[\]]+\[[^\]]+\]\.txt$', re.IGNORECASE),                # 格式7
]

# 来源分类
SHITI_KEYWORDS = ['实体版', '实体书', '实体封面', '实体新修版']
SHITI_VOLUME_PATTERN = re.compile(r'实体[版书]?(1-\d+部|1-\d+卷|1-\d+册|1-\d+|三册|三部|[一二三四五六七八九十]+册|\d+册)')
FANWAI_KEYWORD = '番外'
PLUS_SUFFIX_PATTERN = re.compile(r'\+(.+)$')
JIAODUI_VOLUME_PATTERN = re.compile(r'(校对版?|精校版?|整理校对版?)(1-\d+卷|1-\d+|第[一二三四五六七八九十]+部).*全本')


def generate_new_filename(title, author, suffix, name_format):
    """根据格式生成新文件名"""
    
    # 清理作者名中的多余空格
    author = ' '.join(author.split())
    
    # 添加后缀（如实体版、全本+番外等）
    if suffix:
        title_with_suffix = f"{title}（{suffix}）"
    else:
        title_with_suffix = title
    
    formats = {
        1: f"{title_with_suffix} - {author}.txt",
        2: f"{author} - {title_with_suffix}.txt",
        3: f"{title_with_suffix}_{author}.txt",
        4: f"{author}_{title_with_suffix}.txt",
        5: f"{title_with_suffix}({author}).txt",
        6: f"[{author}]{title_with_suffix}.txt",
        7: f"{title_with_suffix}[{author}].txt",
    }
    
    return formats.get(name_format, formats[1])


def classify_and_rename(filename, name_format):
    """
    分类文件并生成新文件名
    返回: (新文件名, 分类, 是否已符合格式)
    """
    
    # 检查是否已符合目标格式
    for pattern in TARGET_PATTERNS:
        if pattern.match(filename):
            return filename, 'already_ok', True
    
    # 尝试匹配标准格式
    match = STANDARD_PATTERN.match(filename)
    if not match:
        match = NEAR_STANDARD_PATTERN.match(filename)
    
    if not match:
        return filename, 'irregular', False
    
    title = match.group(1).strip()
    source = match.group(2).strip()
    author = match.group(3).strip()
    
    # 分类处理
    suffix = None
    category = 'normal'
    
    # 实体版 + 番外
    if any(kw in source for kw in SHITI_KEYWORDS) and FANWAI_KEYWORD in source:
        suffix = '实体版+番外'
        category = 'shiti_fanwai'
    
    # 实体版（含卷数）
    elif any(kw in source for kw in SHITI_KEYWORDS):
        vol_match = SHITI_VOLUME_PATTERN.search(source)
        if vol_match:
            suffix = f"实体版{vol_match.group(1)}"
        else:
            suffix = '实体版'
        category = 'shiti'
    
    # 校对版/精校版 + 番外
    elif FANWAI_KEYWORD in source:
        plus_match = PLUS_SUFFIX_PATTERN.search(source)
        if plus_match:
            suffix = f"全本+{plus_match.group(1)}"
        else:
            suffix = '全本+番外'
        category = 'fanwai'
    
    # 含+后缀
    elif '+' in source:
        plus_match = PLUS_SUFFIX_PATTERN.search(source)
        if plus_match:
            suffix = f"全本+{plus_match.group(1)}"
            category = 'plus_suffix'
    
    # 校对版多卷
    elif JIAODUI_VOLUME_PATTERN.search(source):
        vol_match = JIAODUI_VOLUME_PATTERN.search(source)
        if vol_match:
            suffix = vol_match.group(2)
            category = 'volume'
    
    # 普通校对版/精校版
    else:
        suffix = None
        category = 'normal'
    
    new_filename = generate_new_filename(title, author, suffix, name_format)
    return new_filename, category, False


# ============================================================
# 配置文件处理
# ============================================================

def get_exe_dir():
    """获取exe所在目录"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def load_config():
    """加载配置文件"""
    exe_dir = get_exe_dir()
    config_path = os.path.join(exe_dir, 'config.ini')
    
    if not os.path.exists(config_path):
        # 创建默认配置
        with open(config_path, 'w', encoding='utf-8') as f:
            f.write(DEFAULT_CONFIG)
        return None, config_path
    
    config = configparser.ConfigParser()
    config.read(config_path, encoding='utf-8')
    
    return config, config_path


def parse_config(config):
    """解析配置"""
    settings = {
        'source_dir': config.get('路径设置', '源文件夹', fallback='').strip(),
        'target_dir': config.get('路径设置', '目标文件夹', fallback='').strip(),
        'function': config.getint('功能选择', '功能', fallback=1),
        'convert_encoding': config.getint('功能选择', '转换编码', fallback=1) == 1,
        'keywords': [kw.strip() for kw in config.get('水印设置', '关键词', fallback='知轩藏书,星舞藏书').split(',')],
        'min_separator': config.getint('水印设置', '分隔线等号数', fallback=5),
        'name_format': config.getint('重命名设置', '文件名格式', fallback=1),
        'max_no_watermark': config.getint('报告设置', '未发现水印展示数量', fallback=200),
        'max_report_lines': config.getint('报告设置', '最大行数', fallback=5000),
    }
    
    # 根据功能选择设置具体操作
    settings['do_watermark'] = settings['function'] in [1, 2]
    settings['do_rename'] = settings['function'] in [1, 3]
    
    return settings


# ============================================================
# 单文件处理（拖拽模式）
# ============================================================

def process_single_file(filepath, settings):
    """处理单个文件（测试模式）"""
    
    print("=" * 60)
    print("单文件测试模式")
    print("=" * 60)
    print(f"\n源文件: {filepath}")
    
    func_names = {1: '完整处理', 2: '仅清除水印', 3: '仅重命名'}
    print(f"功能: {func_names.get(settings['function'], '未知')}")
    print()
    
    # 读取文件
    content, original_encoding, has_bom = read_file(filepath)
    print(f"原编码: {original_encoding}" + (" (有BOM)" if has_bom else ""))
    
    # 处理内容
    head_removed = False
    tail_removed = False
    
    if settings['do_watermark']:
        content, head_removed, tail_removed = clean_watermark(
            content, settings['keywords'], settings['min_separator']
        )
        
        if head_removed or tail_removed:
            status = []
            if head_removed:
                status.append("开头已清除")
            if tail_removed:
                status.append("结尾已清除")
            print(f"水印: {', '.join(status)}")
        else:
            print("水印: 未发现")
    
    # 计算新文件名
    original_name = os.path.basename(filepath)
    if settings['do_rename']:
        new_filename, category, already_ok = classify_and_rename(original_name, settings['name_format'])
        if already_ok:
            print(f"文件名: 已符合格式，无需修改")
        else:
            print(f"文件名: {new_filename}")
    else:
        new_filename = original_name
        print(f"文件名: 不修改")
    
    # 输出到exe目录
    exe_dir = get_exe_dir()
    output_path = os.path.join(exe_dir, new_filename)
    
    # 避免覆盖
    if os.path.exists(output_path):
        base, ext = os.path.splitext(new_filename)
        output_path = os.path.join(exe_dir, f"{base}_测试{ext}")
    
    # 写入文件
    with open(output_path, 'w', encoding='utf-8', newline='') as f:
        f.write(content)
    
    print(f"\n已输出到: {output_path}")
    print("\n" + "=" * 60)
    input("按回车键退出...")


# ============================================================
# 批量处理
# ============================================================

def process_batch(settings):
    """批量处理文件夹"""
    
    source_dir = settings['source_dir']
    target_dir = settings['target_dir'] or source_dir
    
    # 创建目标文件夹
    if target_dir != source_dir and not os.path.exists(target_dir):
        os.makedirs(target_dir)
    
    # 获取文件列表
    source_path = Path(source_dir)
    files = [f for f in source_path.iterdir() 
             if f.suffix.lower() == '.txt' and not f.name.startswith('!')]
    
    total = len(files)
    print(f"\n找到 {total} 个 txt 文件")
    print("=" * 60)
    
    # 结果统计
    results = {
        'encoding_converted': [],
        'encoding_already_utf8': [],
        'watermark_head': [],
        'watermark_tail': [],
        'watermark_both': [],
        'watermark_none': [],
        'renamed': [],
        'already_ok': [],
        'irregular': [],
        'duplicate': [],
        'errors': [],
    }
    
    # 重命名映射（用于检测重名）
    rename_map = {}
    
    # 第一遍：分析所有文件
    print("正在分析文件...")
    for i, filepath in enumerate(files):
        if (i + 1) % 500 == 0:
            print(f"  分析中... {i + 1}/{total}")
        
        try:
            original_name = filepath.name
            
            # 计算新文件名
            if settings['do_rename']:
                new_filename, category, already_ok = classify_and_rename(original_name, settings['name_format'])
            else:
                new_filename = original_name
                category = 'no_rename'
                already_ok = True
            
            # 记录重命名映射
            if new_filename != original_name:
                if new_filename not in rename_map:
                    rename_map[new_filename] = []
                rename_map[new_filename].append(original_name)
        
        except Exception as e:
            results['errors'].append({
                'filename': filepath.name,
                'error': str(e),
                'stage': '分析'
            })
    
    # 检测重名
    duplicate_targets = {k: v for k, v in rename_map.items() if len(v) > 1}
    duplicate_files = set()
    for target, sources in duplicate_targets.items():
        for src in sources:
            duplicate_files.add(src)
            results['duplicate'].append({
                'original': src,
                'target': target
            })
    
    # 第二遍：处理文件
    print("\n正在处理文件...")
    for i, filepath in enumerate(files):
        if (i + 1) % 500 == 0:
            print(f"  处理中... {i + 1}/{total}")
        
        original_name = filepath.name
        
        # 跳过重名文件
        if original_name in duplicate_files:
            continue
        
        try:
            # 读取文件
            content, original_encoding, has_bom = read_file(filepath)
            
            # 记录编码转换
            if original_encoding.lower() not in ['utf-8', 'utf8']:
                results['encoding_converted'].append({
                    'filename': original_name,
                    'from': original_encoding
                })
            else:
                results['encoding_already_utf8'].append(original_name)
            
            # 水印处理
            head_removed = False
            tail_removed = False
            
            if settings['do_watermark']:
                content, head_removed, tail_removed = clean_watermark(
                    content, settings['keywords'], settings['min_separator']
                )
                
                if head_removed and tail_removed:
                    results['watermark_both'].append(original_name)
                elif head_removed:
                    results['watermark_head'].append(original_name)
                elif tail_removed:
                    results['watermark_tail'].append(original_name)
                else:
                    # 记录无水印文件的首尾10行
                    lines = content.split('\n')
                    results['watermark_none'].append({
                        'filename': original_name,
                        'encoding': original_encoding,
                        'total_lines': len(lines),
                        'head_lines': lines[:10],
                        'tail_lines': lines[-10:] if len(lines) > 10 else []
                    })
            
            # 文件名处理
            if settings['do_rename']:
                new_filename, category, already_ok = classify_and_rename(original_name, settings['name_format'])
                
                if already_ok:
                    results['already_ok'].append(original_name)
                elif category == 'irregular':
                    results['irregular'].append(original_name)
                else:
                    results['renamed'].append({
                        'original': original_name,
                        'new': new_filename,
                        'category': category
                    })
            else:
                new_filename = original_name
            
            # 确定输出路径
            if target_dir == source_dir:
                # 原地修改
                output_path = filepath
                temp_path = filepath.with_suffix('.tmp')
                
                # 写入临时文件
                with open(temp_path, 'w', encoding='utf-8', newline='') as f:
                    f.write(content)
                
                # 删除原文件
                os.remove(filepath)
                
                # 重命名临时文件
                final_path = filepath.parent / new_filename
                os.rename(temp_path, final_path)
            else:
                # 输出到目标文件夹
                output_path = Path(target_dir) / new_filename
                with open(output_path, 'w', encoding='utf-8', newline='') as f:
                    f.write(content)
        
        except Exception as e:
            results['errors'].append({
                'filename': original_name,
                'error': str(e),
                'stage': '处理'
            })

    print("  处理完成!")

    # 如果有重名，强制提醒用户
    if results['duplicate']:
        print("\n" + "!" * 60)
        print("[警告] 发现重名文件，以下文件未处理：")
        print("!" * 60)

        by_target = {}
        for r in results['duplicate']:
            target = r['target']
            if target not in by_target:
                by_target[target] = []
            by_target[target].append(r['original'])

        for target, originals in by_target.items():
            print(f"\n目标文件名: {target}")
            for orig in originals:
                print(f"  - {orig}")

        print("\n" + "!" * 60)
        input("请查看以上重名文件，按回车键继续...")

    return results


# ============================================================
# 生成报告
# ============================================================

def generate_report(results, settings, output_dir):
    """生成处理报告"""

    report_filename = "!整理报告.txt"
    report_path = os.path.join(get_exe_dir(), report_filename)
    
    func_names = {1: '完整处理', 2: '仅清除水印', 3: '仅重命名'}
    format_names = {
        1: '书名 - 作者.txt',
        2: '作者 - 书名.txt',
        3: '书名_作者.txt',
        4: '作者_书名.txt',
        5: '书名(作者).txt',
        6: '[作者]书名.txt',
        7: '书名[作者].txt',
    }
    
    with open(report_path, 'w', encoding='utf-8') as file:
        f = ReportWriter(file, settings['max_report_lines'])
        
        f.write("=" * 80 + "\n")
        f.write("TXT小说整理报告\n")
        f.write("=" * 80 + "\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"源文件夹: {settings['source_dir']}\n")
        if settings['target_dir'] and settings['target_dir'] != settings['source_dir']:
            f.write(f"目标文件夹: {settings['target_dir']}\n")
        f.write("\n")
        
        f.write("[功能配置]\n")
        f.write("-" * 40 + "\n")
        f.write(f"  功能模式: {func_names.get(settings['function'], '未知')}\n")
        f.write(f"  转换编码: {'是' if settings['convert_encoding'] else '否'}\n")
        if settings['do_watermark']:
            f.write(f"  清除水印: 是 (关键词: {', '.join(settings['keywords'])})\n")
        if settings['do_rename']:
            f.write(f"  重命名: 是 (格式: {format_names.get(settings['name_format'], '未知')})\n")
        f.write("\n")
        
        # 统计概览
        total_files = (len(results['encoding_converted']) + len(results['encoding_already_utf8']))
        watermark_cleaned = (len(results['watermark_head']) + len(results['watermark_tail']) + 
                           len(results['watermark_both']))
        
        f.write("=" * 80 + "\n")
        f.write("[统计概览]\n")
        f.write("=" * 80 + "\n")
        f.write(f"  总文件数: {total_files}\n")
        f.write("\n")
        
        f.write("  编码转换:\n")
        f.write(f"    - 已转换为UTF-8: {len(results['encoding_converted'])} 个\n")
        f.write(f"    - 原本是UTF-8: {len(results['encoding_already_utf8'])} 个\n")
        f.write("\n")
        
        if settings['do_watermark']:
            f.write("  水印清除:\n")
            f.write(f"    - 清除开头+结尾: {len(results['watermark_both'])} 个\n")
            f.write(f"    - 仅清除开头: {len(results['watermark_head'])} 个\n")
            f.write(f"    - 仅清除结尾: {len(results['watermark_tail'])} 个\n")
            f.write(f"    - 未发现水印: {len(results['watermark_none'])} 个\n")
            f.write("\n")
        
        if settings['do_rename']:
            f.write("  文件重命名:\n")
            f.write(f"    - 已重命名: {len(results['renamed'])} 个\n")
            f.write(f"    - 已符合格式: {len(results['already_ok'])} 个\n")
            f.write(f"    - 重名跳过: {len(results['duplicate'])} 个\n")
            f.write(f"    - 非标准格式: {len(results['irregular'])} 个\n")
            f.write("\n")
        
        if results['errors']:
            f.write(f"  处理错误: {len(results['errors'])} 个\n")
            f.write("\n")
        
        # 重名警告
        if results['duplicate']:
            f.write("=" * 80 + "\n")
            f.write(f"[重名警告] 共 {len(results['duplicate'])} 个文件\n")
            f.write("以下文件重命名后会产生相同文件名，已全部跳过\n")
            f.write("=" * 80 + "\n")
            
            by_target = {}
            for r in results['duplicate']:
                target = r['target']
                if target not in by_target:
                    by_target[target] = []
                by_target[target].append(r['original'])
            
            for target, originals in by_target.items():
                f.write(f"\n目标文件名: {target}\n")
                f.write(f"涉及 {len(originals)} 个源文件:\n")
                for orig in originals:
                    f.write(f"  - {orig}\n")
            f.write("\n")
        
        # 未发现水印的文件
        if results['watermark_none']:
            f.write("=" * 80 + "\n")
            f.write(f"[未发现水印] 共 {len(results['watermark_none'])} 个文件\n")
            f.write("以下文件未检测到配置的水印关键词，可能包含其他来源的广告\n")
            f.write("=" * 80 + "\n\n")
            
            show_count = min(len(results['watermark_none']), settings['max_no_watermark'])
            
            for idx, r in enumerate(results['watermark_none'][:show_count], 1):
                f.write("-" * 80 + "\n")
                f.write(f"[{idx}/{len(results['watermark_none'])}] {r['filename']}\n")
                f.write(f"编码: {r.get('encoding', '未知')} | 总行数: {r.get('total_lines', '未知')}\n")
                f.write("-" * 80 + "\n")
                
                f.write("[开头10行]\n")
                head_lines = r.get('head_lines', [])
                for i, line in enumerate(head_lines, 1):
                    display_line = line[:70] + '...' if len(line) > 70 else line
                    f.write(f"  {i:2}: {display_line}\n")
                f.write("\n")
                
                tail_lines = r.get('tail_lines', [])
                if tail_lines:
                    f.write("[结尾10行]\n")
                    total_lines = r.get('total_lines', len(head_lines))
                    start_num = total_lines - len(tail_lines) + 1
                    for i, line in enumerate(tail_lines):
                        display_line = line[:70] + '...' if len(line) > 70 else line
                        f.write(f"  {start_num + i}: {display_line}\n")
                f.write("\n")
            
            if len(results['watermark_none']) > show_count:
                f.write(f"\n... 还有 {len(results['watermark_none']) - show_count} 个文件未展示\n")
                f.write("如需查看更多，请增大配置中的 未发现水印展示数量 值\n\n")
        
        # 非标准格式文件
        if results['irregular']:
            f.write("=" * 80 + "\n")
            f.write(f"[非标准格式] 共 {len(results['irregular'])} 个文件\n")
            f.write("以下文件名格式无法识别，需手动处理\n")
            f.write("=" * 80 + "\n")
            for name in results['irregular']:
                f.write(f"  {name}\n")
            f.write("\n")
        
        # 重命名详情
        if results['renamed']:
            f.write("=" * 80 + "\n")
            f.write(f"[重命名详情] 共 {len(results['renamed'])} 个文件\n")
            f.write("=" * 80 + "\n")
            for r in results['renamed']:
                f.write(f"原: {r['original']}\n")
                f.write(f"新: {r['new']}\n\n")
        
        # 错误
        if results['errors']:
            f.write("=" * 80 + "\n")
            f.write(f"[处理错误] 共 {len(results['errors'])} 个\n")
            f.write("=" * 80 + "\n")
            for r in results['errors']:
                f.write(f"文件: {r['filename']}\n")
                f.write(f"阶段: {r['stage']}\n")
                f.write(f"错误: {r['error']}\n\n")
    
    return report_path


# ============================================================
# 主程序
# ============================================================

def main():
    print("=" * 60)
    print("TXT小说整理工具")
    print("=" * 60)
    
    # 加载配置
    config, config_path = load_config()
    
    if config is None:
        print(f"\n首次运行，已创建配置文件:")
        print(f"  {config_path}")
        print("\n请修改配置文件后重新运行程序")
        print("\n" + "=" * 60)
        input("按回车键退出...")
        return
    
    settings = parse_config(config)
    
    # 检查是否有拖拽的文件
    if len(sys.argv) > 1:
        # 单文件测试模式
        filepath = sys.argv[1]
        if os.path.isfile(filepath) and filepath.lower().endswith('.txt'):
            process_single_file(filepath, settings)
            return
        else:
            print(f"\n错误: 不是有效的txt文件: {filepath}")
            input("按回车键退出...")
            return
    
    # 批量处理模式
    if not settings['source_dir']:
        print("\n错误: 请在配置文件中设置源文件夹路径")
        print(f"配置文件: {config_path}")
        input("\n按回车键退出...")
        return
    
    if not os.path.exists(settings['source_dir']):
        print(f"\n错误: 源文件夹不存在: {settings['source_dir']}")
        input("\n按回车键退出...")
        return
    
    # 显示配置摘要
    func_names = {1: '完整处理', 2: '仅清除水印', 3: '仅重命名'}
    format_names = {
        1: '书名 - 作者.txt',
        2: '作者 - 书名.txt',
        3: '书名_作者.txt',
        4: '作者_书名.txt',
        5: '书名(作者).txt',
        6: '[作者]书名.txt',
        7: '书名[作者].txt',
    }
    
    print(f"\n源文件夹: {settings['source_dir']}")
    if settings['target_dir'] and settings['target_dir'] != settings['source_dir']:
        print(f"目标文件夹: {settings['target_dir']}")
    else:
        print("目标文件夹: (原地修改)")
    print(f"功能模式: {func_names.get(settings['function'], '未知')}")
    print(f"转换编码: {'是' if settings['convert_encoding'] else '否'}")
    if settings['do_watermark']:
        print(f"水印关键词: {', '.join(settings['keywords'])}")
    if settings['do_rename']:
        print(f"文件名格式: {format_names.get(settings['name_format'], '未知')}")
    
    print("\n" + "-" * 60)
    input("按回车键开始处理...")
    
    # 执行处理
    results = process_batch(settings)
    
    # 生成报告
    output_dir = settings['target_dir'] or settings['source_dir']
    report_path = generate_report(results, settings, output_dir)
    
    # 显示统计摘要
    print("\n" + "=" * 60)
    print("[完成]")
    print("-" * 40)
    print(f"  编码转换: {len(results['encoding_converted'])} 个")
    
    if settings['do_watermark']:
        watermark_total = (len(results['watermark_head']) + len(results['watermark_tail']) + 
                         len(results['watermark_both']))
        print(f"  水印清除: {watermark_total} 个")
        print(f"  未发现水印: {len(results['watermark_none'])} 个")
    
    if settings['do_rename']:
        print(f"  文件重命名: {len(results['renamed'])} 个")
        if results['duplicate']:
            print(f"  重名跳过: {len(results['duplicate'])} 个")
        if results['irregular']:
            print(f"  非标准格式: {len(results['irregular'])} 个")
    
    if results['errors']:
        print(f"  处理错误: {len(results['errors'])} 个")
    
    print(f"\n报告已保存: {report_path}")
    print("=" * 60)
    input("\n按回车键退出...")


if __name__ == "__main__":
    main()
