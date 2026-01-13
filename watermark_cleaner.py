# -*- coding: utf-8 -*-
"""
================================================================================
TXT小说水印清除工具 (Watermark Cleaner)
================================================================================

【工具说明】
--------------------------------------------------------------------------------
本工具专门用于清除"知轩藏书"网站的广告水印。

知轩藏书水印格式：
  ==========================================================
  更多精校小说尽在知轩藏书下载：https://zxcs.xxx/
  ==========================================================

检测规则（三重验证，缺一不可）：
  1. 某行包含 5 个以上连续 "=" 号
  2. 下一行包含 "知轩藏书" 关键词
  3. 再下一行包含 5 个以上连续 "=" 号

只有同时满足以上三个条件才会删除，避免误删正文内容。

【功能说明】
--------------------------------------------------------------------------------
1. 清除文件开头的知轩藏书水印（扫描前10行）
2. 清除文件结尾的知轩藏书水印（扫描后10行）
3. 清除 UTF-8 BOM 标记
4. 删除空字符 \\x00
5. 清除首尾空行（水印删除后产生的）
6. 清除首行和尾行的行尾空格
7. 统一输出为 UTF-8 编码

【重要提示】
--------------------------------------------------------------------------------
⚠️ 本工具只针对"知轩藏书"水印，其他来源的广告不会被清除
⚠️ 运行后会生成报告，列出所有未发现水印的文件，建议手动检查这些文件
⚠️ 首次运行请保持 DRY_RUN = True（预览模式），确认无误后再改为 False

【使用方法】
--------------------------------------------------------------------------------
1. 修改下方 SOURCE_DIR 为你的小说文件夹路径
2. 运行脚本，查看预览报告
3. 确认无误后，将 DRY_RUN 改为 False
4. 再次运行，执行实际清除

================================================================================
"""

import os
import re
from pathlib import Path
from datetime import datetime

# ============================================================
# 配置区域 ⚠️ 请根据需要修改
# ============================================================

# 源文件夹路径（请修改为你的实际路径）
SOURCE_DIR = r"D:\小说\待整理"

# 运行模式
# True  = 预览模式（仅生成报告，不修改文件）
# False = 执行模式（实际修改文件）
DRY_RUN = True

# 备份设置
# True  = 修改前备份原文件（生成 .bak 文件）
# False = 不备份（节省空间）
BACKUP_FILES = False

# 输出编码
# 'utf-8'   = 统一转换为 UTF-8（推荐）
# 'original' = 保持原文件编码
OUTPUT_ENCODING = 'utf-8'

# ------------------------------------------------------------
# 水印检测设置
# ------------------------------------------------------------
WATERMARK_KEYWORD = "知轩藏书"    # 水印关键词
MIN_SEPARATOR_COUNT = 5          # 分隔线最少 "=" 数量
SCAN_LINES = 10                  # 扫描首尾行数

# ------------------------------------------------------------
# 基础清理（默认开启，几乎不耗时）
# ------------------------------------------------------------
REMOVE_BOM = True                # 清除 UTF-8 BOM 标记
REMOVE_NULL_CHARS = True         # 删除空字符 \x00
# 注：首尾空行、首尾行尾空格在删除水印后自动清理，无需配置

# ------------------------------------------------------------
# 全文清理（默认关闭，需遍历全文，耗时较长）
# ------------------------------------------------------------
# 清除全文所有行的行尾空格
STRIP_ALL_TRAILING_SPACES = False

# 统一换行符为 \n（适合跨平台使用）
NORMALIZE_NEWLINE = False

# 连续多个空行压缩为1行（可能影响作者原有的排版意图，谨慎开启）
COMPRESS_BLANK_LINES = False


# ============================================================
# 以下是程序代码，一般不需要修改
# ============================================================

def detect_encoding(raw_data):
    """检测文件编码"""
    try:
        import chardet
        result = chardet.detect(raw_data[:20000])
        encoding = result.get('encoding', 'utf-8')
        # 统一处理 GB 系列编码
        if encoding and encoding.lower() in ['gb2312', 'gbk', 'gb18030']:
            return 'gb18030'  # gb18030 兼容性最好
        return encoding or 'utf-8'
    except ImportError:
        # 如果没有 chardet，尝试常见编码
        return 'gb18030'


def read_file(filepath):
    """读取文件内容"""
    with open(filepath, 'rb') as f:
        raw = f.read()
    
    # 检测并清除 BOM
    has_bom = False
    if raw.startswith(b'\xef\xbb\xbf'):
        has_bom = True
        if REMOVE_BOM:
            raw = raw[3:]
    
    # 检测编码
    encoding = detect_encoding(raw)
    
    # 解码
    try:
        content = raw.decode(encoding)
    except:
        try:
            content = raw.decode('gb18030')
        except:
            content = raw.decode('utf-8', errors='ignore')
    
    return content, encoding, has_bom


def find_watermark(lines, start, end):
    """
    在指定行范围内查找水印（滑动窗口，跳过空行）
    
    水印格式（三重验证）：
      1. 某行包含 5+ 个 "="
      2. 下一非空行包含 "知轩藏书"
      3. 再下一非空行包含 5+ 个 "="
    
    返回：(起始行索引, 结束行索引) 或 None
    """
    i = max(0, start)
    limit = min(end, len(lines))
    
    while i < limit - 2:
        line1 = lines[i].strip()
        
        # 第一行：检查是否是分隔线
        if line1.count('=') >= MIN_SEPARATOR_COUNT:
            # 找第二个非空行
            j = i + 1
            while j < limit and lines[j].strip() == '':
                j += 1
            
            if j < limit:
                line2 = lines[j].strip()
                
                # 第二行：检查是否包含关键词
                if WATERMARK_KEYWORD in line2:
                    # 找第三个非空行
                    k = j + 1
                    while k < limit and lines[k].strip() == '':
                        k += 1
                    
                    if k < limit:
                        line3 = lines[k].strip()
                        
                        # 第三行：检查是否是分隔线
                        if line3.count('=') >= MIN_SEPARATOR_COUNT:
                            # 找到水印！返回从第一行到第三行（包含中间的空行）
                            return (i, k + 1)
        
        i += 1
    
    return None


def clean_content(content):
    """清理文件内容"""
    
    # 1. 删除空字符
    if REMOVE_NULL_CHARS and '\x00' in content:
        content = content.replace('\x00', '')
    
    # 2. 统一换行符为 \n（便于处理）
    # 注意：某些文件可能有异常的 \r\r\n 换行符，需要先处理
    content = content.replace('\r\r\n', '\n')  # 异常情况：\r\r\n -> \n
    content = content.replace('\r\n', '\n')    # Windows: \r\n -> \n
    content = content.replace('\r', '\n')      # 老Mac: \r -> \n
    
    # 3. 分割成行
    lines = content.split('\n')
    
    # 4. 查找并删除开头水印
    head_removed = False
    head_match = find_watermark(lines, 0, SCAN_LINES)
    if head_match:
        start, end = head_match
        lines = lines[:start] + lines[end:]
        head_removed = True
    
    # 5. 查找并删除结尾水印
    tail_removed = False
    tail_match = find_watermark(lines, len(lines) - SCAN_LINES, len(lines))
    if tail_match:
        start, end = tail_match
        lines = lines[:start] + lines[end:]
        tail_removed = True
    
    # 6. 全文清理（可选）
    if STRIP_ALL_TRAILING_SPACES:
        lines = [line.rstrip() for line in lines]
    
    if COMPRESS_BLANK_LINES:
        new_lines = []
        prev_blank = False
        for line in lines:
            is_blank = line.strip() == ''
            if is_blank and prev_blank:
                continue
            new_lines.append(line)
            prev_blank = is_blank
        lines = new_lines
    
    # 7. 清除首尾空行
    while lines and lines[0].strip() == '':
        lines.pop(0)
    while lines and lines[-1].strip() == '':
        lines.pop()
    
    # 8. 清除首行和尾行的行尾空格
    if lines:
        lines[0] = lines[0].rstrip()
        if len(lines) > 1:
            lines[-1] = lines[-1].rstrip()
    
    # 9. 合并
    if NORMALIZE_NEWLINE:
        content = '\n'.join(lines)
    else:
        # 保持 Windows 换行符
        content = '\r\n'.join(lines)
    
    return content, head_removed, tail_removed


def process_files_preview(source_dir, sample_count=5):
    """
    预览模式：随机抽取文件展示修改前后对比
    不修改任何源文件
    """
    import random
    
    source_path = Path(source_dir)
    files = [f for f in source_path.iterdir() if f.suffix.lower() == '.txt' and not f.name.startswith('!')]
    
    total = len(files)
    print(f"找到 {total} 个 txt 文件")
    print("=" * 60)
    
    # 随机抽取样本（不足则全选）
    sample_size = min(sample_count, total)
    sample_files = random.sample(files, sample_size)
    
    print(f"预览模式：随机抽取 {sample_size} 个文件展示对比效果")
    print("=" * 60)
    
    results = {
        'samples': [],        # 抽样结果
        'total_files': total,
    }
    
    for filepath in sample_files:
        try:
            # 读取文件
            content, original_encoding, has_bom = read_file(filepath)
            
            # 保存原始内容的前15行和后15行
            original_lines = content.replace('\r\n', '\n').split('\n')
            original_head = original_lines[:15]
            original_tail = original_lines[-15:] if len(original_lines) > 15 else []
            
            # 清理内容
            new_content, head_removed, tail_removed = clean_content(content)
            
            # 新内容的前15行和后15行
            new_lines = new_content.replace('\r\n', '\n').split('\n')
            new_head = new_lines[:15]
            new_tail = new_lines[-15:] if len(new_lines) > 15 else []
            
            results['samples'].append({
                'filename': filepath.name,
                'encoding': original_encoding,
                'has_bom': has_bom,
                'head_removed': head_removed,
                'tail_removed': tail_removed,
                'original_head': original_head,
                'original_tail': original_tail,
                'new_head': new_head,
                'new_tail': new_tail,
                'original_lines': len(original_lines),
                'new_lines': len(new_lines),
            })
            
        except Exception as e:
            results['samples'].append({
                'filename': filepath.name,
                'error': str(e),
            })
    
    return results


def process_files_execute(source_dir):
    """
    执行模式：处理所有文件
    """
    source_path = Path(source_dir)
    files = [f for f in source_path.iterdir() if f.suffix.lower() == '.txt' and not f.name.startswith('!')]
    
    total = len(files)
    print(f"找到 {total} 个 txt 文件")
    print("=" * 60)
    
    results = {
        'processed': [],      # 已处理（有水印）
        'no_watermark': [],   # 无水印
        'errors': [],         # 错误
        'head_count': 0,      # 清除开头水印数
        'tail_count': 0,      # 清除结尾水印数
    }
    
    for i, filepath in enumerate(files):
        # 进度显示
        if (i + 1) % 500 == 0 or i == 0:
            print(f"  处理中... {i + 1}/{total} ({(i + 1) * 100 // total}%)")
        
        try:
            # 读取文件
            content, original_encoding, has_bom = read_file(filepath)
            
            # 清理内容
            new_content, head_removed, tail_removed = clean_content(content)
            
            # 统计
            if head_removed:
                results['head_count'] += 1
            if tail_removed:
                results['tail_count'] += 1
            
            # 记录结果
            if head_removed or tail_removed:
                results['processed'].append({
                    'filename': filepath.name,
                    'path': filepath,
                    'head_removed': head_removed,
                    'tail_removed': tail_removed,
                    'had_bom': has_bom,
                    'original_encoding': original_encoding,
                })
                
                # 执行写入
                # 备份
                if BACKUP_FILES:
                    backup_path = filepath.with_suffix('.txt.bak')
                    with open(filepath, 'rb') as f:
                        with open(backup_path, 'wb') as bf:
                            bf.write(f.read())
                
                # 写入
                out_encoding = 'utf-8' if OUTPUT_ENCODING == 'utf-8' else original_encoding
                with open(filepath, 'w', encoding=out_encoding, newline='') as f:
                    f.write(new_content)
            else:
                # 无水印文件：保存首尾10行用于报告展示
                lines = content.replace('\r\r\n', '\n').replace('\r\n', '\n').replace('\r', '\n').split('\n')
                head_lines = lines[:10]
                tail_lines = lines[-10:] if len(lines) > 10 else []
                
                results['no_watermark'].append({
                    'filename': filepath.name,
                    'path': filepath,
                    'encoding': original_encoding,
                    'head_lines': head_lines,
                    'tail_lines': tail_lines,
                    'total_lines': len(lines),
                })
                    
        except Exception as e:
            results['errors'].append({
                'filename': filepath.name,
                'error': str(e),
            })
    
    print(f"  处理完成！")
    return results


def print_report_preview(results):
    """打印预览报告（对比展示）"""
    
    print(f"\n{'=' * 70}")
    print(f"水印清除预览报告 【预览模式 - 不修改文件】")
    print(f"{'=' * 70}")
    
    print(f"\n📊 总文件数: {results['total_files']}")
    print(f"📋 抽样数量: {len(results['samples'])}")
    
    for i, sample in enumerate(results['samples'], 1):
        print(f"\n{'━' * 70}")
        print(f"【样本 {i}】{sample['filename']}")
        print(f"{'━' * 70}")
        
        if 'error' in sample:
            print(f"❌ 错误: {sample['error']}")
            continue
        
        print(f"编码: {sample['encoding']} | BOM: {'有' if sample['has_bom'] else '无'}")
        print(f"行数变化: {sample['original_lines']} → {sample['new_lines']}")
        print(f"水印检测: 开头{'✓' if sample['head_removed'] else '✗'} | 结尾{'✓' if sample['tail_removed'] else '✗'}")
        
        # 开头对比
        if sample['head_removed']:
            print(f"\n┌─ 开头对比（前15行）─────────────────────────")
            print(f"│ 【修改前】")
            for j, line in enumerate(sample['original_head'], 1):
                print(f"│ {j:2}: {line[:60]}{'...' if len(line) > 60 else ''}")
            print(f"│")
            print(f"│ 【修改后】")
            for j, line in enumerate(sample['new_head'], 1):
                print(f"│ {j:2}: {line[:60]}{'...' if len(line) > 60 else ''}")
            print(f"└────────────────────────────────────────────")
        
        # 结尾对比
        if sample['tail_removed']:
            print(f"\n┌─ 结尾对比（后15行）─────────────────────────")
            print(f"│ 【修改前】")
            start_num = sample['original_lines'] - len(sample['original_tail']) + 1
            for j, line in enumerate(sample['original_tail']):
                print(f"│ {start_num + j:2}: {line[:60]}{'...' if len(line) > 60 else ''}")
            print(f"│")
            print(f"│ 【修改后】")
            start_num = sample['new_lines'] - len(sample['new_tail']) + 1
            for j, line in enumerate(sample['new_tail']):
                print(f"│ {start_num + j:2}: {line[:60]}{'...' if len(line) > 60 else ''}")
            print(f"└────────────────────────────────────────────")
        
        if not sample['head_removed'] and not sample['tail_removed']:
            print(f"\n⚠️ 未检测到知轩藏书水印，可能有其他来源广告")


def print_report_execute(results):
    """打印执行报告"""
    
    print(f"\n{'=' * 60}")
    print(f"水印清除报告 【执行模式】")
    print(f"{'=' * 60}")
    
    total = len(results['processed']) + len(results['no_watermark']) + len(results['errors'])
    
    print(f"\n【统计概览】")
    print(f"  总文件数          : {total}")
    print(f"  已清除水印        : {len(results['processed'])}")
    print(f"    - 开头水印      : {results['head_count']}")
    print(f"    - 结尾水印      : {results['tail_count']}")
    print(f"  未发现水印        : {len(results['no_watermark'])}")
    print(f"  处理错误          : {len(results['errors'])}")
    
    # 未发现水印的文件
    if results['no_watermark']:
        print(f"\n{'─' * 60}")
        print(f"【⚠️ 未发现知轩藏书水印】共 {len(results['no_watermark'])} 个")
        print(f"说明：可能包含其他来源的广告，建议手动检查")
        print(f"{'─' * 60}")
        for r in results['no_watermark'][:20]:
            print(f"  {r['filename']}")
        if len(results['no_watermark']) > 20:
            print(f"  ... 等共 {len(results['no_watermark'])} 个文件")
    
    # 错误
    if results['errors']:
        print(f"\n{'─' * 60}")
        print(f"【❌ 处理错误】共 {len(results['errors'])} 个")
        print(f"{'─' * 60}")
        for r in results['errors']:
            print(f"  {r['filename']}: {r['error']}")


def save_report_preview(results, source_dir):
    """保存预览报告"""
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    report_filename = f"!水印清除报告_预览_{timestamp}.txt"
    output_path = os.path.join(source_dir, report_filename)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("TXT小说水印清除预览报告\n")
        f.write("=" * 80 + "\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"运行模式: 预览模式（不修改文件）\n")
        f.write(f"源文件夹: {source_dir}\n")
        f.write(f"检测关键词: {WATERMARK_KEYWORD}\n")
        f.write(f"总文件数: {results['total_files']}\n")
        f.write(f"抽样数量: {len(results['samples'])}\n")
        f.write("\n")
        
        for i, sample in enumerate(results['samples'], 1):
            f.write("=" * 80 + "\n")
            f.write(f"【样本 {i}】{sample['filename']}\n")
            f.write("=" * 80 + "\n")
            
            if 'error' in sample:
                f.write(f"❌ 错误: {sample['error']}\n\n")
                continue
            
            f.write(f"编码: {sample['encoding']} | BOM: {'有' if sample['has_bom'] else '无'}\n")
            f.write(f"行数变化: {sample['original_lines']} → {sample['new_lines']}\n")
            f.write(f"水印检测: 开头{'✓' if sample['head_removed'] else '✗'} | 结尾{'✓' if sample['tail_removed'] else '✗'}\n\n")
            
            # 开头对比
            if sample['head_removed']:
                f.write("┌─ 开头对比（前15行）─────────────────────────\n")
                f.write("│ 【修改前】\n")
                for j, line in enumerate(sample['original_head'], 1):
                    f.write(f"│ {j:2}: {line[:70]}\n")
                f.write("│\n")
                f.write("│ 【修改后】\n")
                for j, line in enumerate(sample['new_head'], 1):
                    f.write(f"│ {j:2}: {line[:70]}\n")
                f.write("└────────────────────────────────────────────\n\n")
            
            # 结尾对比
            if sample['tail_removed']:
                f.write("┌─ 结尾对比（后15行）─────────────────────────\n")
                f.write("│ 【修改前】\n")
                start_num = sample['original_lines'] - len(sample['original_tail']) + 1
                for j, line in enumerate(sample['original_tail']):
                    f.write(f"│ {start_num + j:2}: {line[:70]}\n")
                f.write("│\n")
                f.write("│ 【修改后】\n")
                start_num = sample['new_lines'] - len(sample['new_tail']) + 1
                for j, line in enumerate(sample['new_tail']):
                    f.write(f"│ {start_num + j:2}: {line[:70]}\n")
                f.write("└────────────────────────────────────────────\n\n")
            
            if not sample['head_removed'] and not sample['tail_removed']:
                f.write("⚠️ 未检测到知轩藏书水印，可能有其他来源广告\n\n")
    
    print(f"\n📄 预览报告已保存: {output_path}")
    return output_path


def save_report_execute(results, source_dir):
    """保存执行报告"""
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    report_filename = f"!水印清除报告_执行_{timestamp}.txt"
    output_path = os.path.join(source_dir, report_filename)
    
    total = len(results['processed']) + len(results['no_watermark']) + len(results['errors'])
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("TXT小说水印清除报告\n")
        f.write("=" * 80 + "\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"运行模式: 执行模式\n")
        f.write(f"源文件夹: {source_dir}\n")
        f.write(f"检测关键词: {WATERMARK_KEYWORD}\n")
        f.write("\n")
        
        # 统计概览
        f.write("【统计概览】\n")
        f.write("-" * 40 + "\n")
        f.write(f"  总文件数          : {total}\n")
        f.write(f"  已清除水印        : {len(results['processed'])}\n")
        f.write(f"    - 开头水印      : {results['head_count']}\n")
        f.write(f"    - 结尾水印      : {results['tail_count']}\n")
        f.write(f"  未发现水印        : {len(results['no_watermark'])}\n")
        f.write(f"  处理错误          : {len(results['errors'])}\n")
        f.write("\n")
        
        # 未发现水印的文件（展示首尾10行）
        if results['no_watermark']:
            f.write("=" * 80 + "\n")
            f.write(f"【⚠️ 未发现知轩藏书水印的文件】共 {len(results['no_watermark'])} 个\n")
            f.write("说明：以下文件未检测到知轩藏书水印，可能包含其他来源的广告，请检查首尾内容\n")
            f.write("=" * 80 + "\n\n")
            
            for idx, r in enumerate(results['no_watermark'], 1):
                f.write(f"{'─' * 80}\n")
                f.write(f"[{idx}/{len(results['no_watermark'])}] {r['filename']}\n")
                f.write(f"编码: {r.get('encoding', '未知')} | 总行数: {r.get('total_lines', '未知')}\n")
                f.write(f"{'─' * 80}\n")
                
                # 开头10行
                f.write("【开头10行】\n")
                head_lines = r.get('head_lines', [])
                for i, line in enumerate(head_lines, 1):
                    # 截断过长的行
                    display_line = line[:70] + '...' if len(line) > 70 else line
                    f.write(f"  {i:2}: {display_line}\n")
                
                f.write("\n")
                
                # 结尾10行
                tail_lines = r.get('tail_lines', [])
                if tail_lines:
                    f.write("【结尾10行】\n")
                    total_lines = r.get('total_lines', len(head_lines))
                    start_num = total_lines - len(tail_lines) + 1
                    for i, line in enumerate(tail_lines):
                        display_line = line[:70] + '...' if len(line) > 70 else line
                        f.write(f"  {start_num + i}: {display_line}\n")
                
                f.write("\n")
        
        # 已处理的文件（简洁列表）
        if results['processed']:
            f.write("=" * 80 + "\n")
            f.write(f"【✅ 已清除水印的文件】共 {len(results['processed'])} 个\n")
            f.write("=" * 80 + "\n")
            for r in results['processed']:
                status = []
                if r['head_removed']:
                    status.append("开头")
                if r['tail_removed']:
                    status.append("结尾")
                f.write(f"{r['filename']} [{'+'.join(status)}]\n")
            f.write("\n")
        
        # 错误
        if results['errors']:
            f.write("=" * 80 + "\n")
            f.write(f"【❌ 处理错误】共 {len(results['errors'])} 个\n")
            f.write("=" * 80 + "\n")
            for r in results['errors']:
                f.write(f"{r['filename']}: {r['error']}\n")
            f.write("\n")
    
    print(f"\n📄 执行报告已保存: {output_path}")
    return output_path


# ============================================================
# 主程序
# ============================================================
if __name__ == "__main__":
    print("=" * 60)
    print("TXT小说水印清除工具")
    print("Watermark Cleaner")
    print("=" * 60)
    print(f"\n📁 源文件夹: {SOURCE_DIR}")
    print(f"🔧 运行模式: {'预览模式（随机抽样5个文件对比）' if DRY_RUN else '⚠️ 执行模式'}")
    print(f"🎯 检测关键词: {WATERMARK_KEYWORD}")
    print(f"\n功能开关:")
    print(f"  - 清除水印: 是")
    print(f"  - 清除BOM: {'是' if REMOVE_BOM else '否'}")
    print(f"  - 删除空字符: {'是' if REMOVE_NULL_CHARS else '否'}")
    print(f"  - 输出编码: {OUTPUT_ENCODING}")
    print(f"  - 备份文件: {'是' if BACKUP_FILES else '否'}")
    
    # 检查路径
    if not os.path.exists(SOURCE_DIR):
        print(f"\n❌ 错误：文件夹不存在！")
        print(f"   请修改 SOURCE_DIR 为正确路径")
        exit(1)
    
    # 检查 chardet
    try:
        import chardet
    except ImportError:
        print("\n⚠️ 提示：未安装 chardet 库，将使用默认编码")
        print("   建议安装：pip install chardet")
    
    if DRY_RUN:
        # 预览模式：随机抽样对比展示
        print("\n正在随机抽取文件进行预览...")
        results = process_files_preview(SOURCE_DIR, sample_count=5)
        print_report_preview(results)
        save_report_preview(results, SOURCE_DIR)
        
        print("\n" + "=" * 60)
        print("预览完成！")
        print("如果对比结果正确，请将 DRY_RUN 改为 False 后重新运行")
        print("=" * 60)
    else:
        # 执行模式：处理所有文件
        print("\n" + "!" * 60)
        print("⚠️  即将执行实际修改操作！")
        print("    - 文件内容将被修改")
        if BACKUP_FILES:
            print("    - 原文件将备份为 .bak")
        else:
            print("    - 不会备份原文件")
        print("!" * 60)
        confirm = input("\n是否继续？(输入 yes 确认): ")
        if confirm.lower() != 'yes':
            print("已取消操作")
            exit()
        
        print("\n正在处理文件...")
        results = process_files_execute(SOURCE_DIR)
        print_report_execute(results)
        save_report_execute(results, SOURCE_DIR)
        
        print("\n" + "=" * 60)
        print("执行完成！")
        print("=" * 60)
