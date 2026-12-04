import json
import os
from pathlib import Path
from collections import Counter

def find_duplicate_labels(json_path):
    """
    检查单个JSON文件中的重复标签
    
    :param json_path: JSON文件路径
    :return: (是否有重复标签, 重复标签列表, 总标签数)
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 提取所有标签
        labels = []
        if 'shapes' in data:
            for shape in data['shapes']:
                if 'label' in shape:
                    labels.append(shape['label'])
        
        # 统计标签出现次数
        label_counter = Counter(labels)
        
        # 找出重复的标签
        duplicates = {label: count for label, count in label_counter.items() if count > 1}
        
        return len(duplicates) > 0, duplicates, len(labels)
        
    except Exception as e:
        print(f"读取文件 {json_path} 时出错: {str(e)}")
        return False, {}, 0

def check_duplicate_labels_in_folder(folder_path, output_file=None):
    """
    检查文件夹中所有JSON文件的重复标签
    
    :param folder_path: 文件夹路径
    :param output_file: 输出结果文件路径（可选）
    """
    folder = Path(folder_path)
    
    if not folder.exists():
        print(f"错误: 文件夹 {folder_path} 不存在")
        return
    
    json_files = list(folder.glob('*.json'))
    
    if not json_files:
        print(f"在文件夹 {folder_path} 中未找到JSON文件")
        return
    
    print(f"正在检查文件夹: {folder}")
    print(f"找到 {len(json_files)} 个JSON文件")
    
    results = []
    files_with_duplicates = 0
    
    for json_file in json_files:
        has_duplicates, duplicates, total_labels = find_duplicate_labels(json_file)
        
        result = {
            'file': json_file.name,
            'has_duplicates': has_duplicates,
            'duplicates': duplicates,
            'total_labels': total_labels
        }
        results.append(result)
        
        if has_duplicates:
            files_with_duplicates += 1
    
    # 统计汇总信息
    print("=" * 80)
    print("汇总结果:")
    print(f"检查文件总数: {len(json_files)}")
    print(f"有重复标签的文件数: {files_with_duplicates}")
    print(f"无重复标签的文件数: {len(json_files) - files_with_duplicates}")
    
    # 列出有重复标签的文件
    if files_with_duplicates > 0:
        print("\n有重复标签的文件列表:")
        for result in results:
            if result['has_duplicates']:
                dup_info = ", ".join([f"'{label}'({count}次)" for label, count in result['duplicates'].items()])
                print(f"  {result['file']}: {dup_info}")
    
    # 输出到文件
    if output_file:
        export_results(results, output_file)
        print(f"\n详细结果已导出到: {output_file}")

def export_results(results, output_file):
    """将结果导出到文件"""
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("JSON文件重复标签检查报告\n")
            f.write("=" * 50 + "\n\n")

            for result in results:     
                if result['has_duplicates']:
                    f.write(f"文件: {result['file']}\n")
                    f.write(f"总标签数: {result['total_labels']}\n")
                    f.write("重复标签:")
                    for label, count in result['duplicates'].items():
                        f.write(f"  '{label}': 出现 {count} 次\n")
                    f.write("-" * 30 + "\n")
            
            # 汇总信息
            files_with_duplicates = sum(1 for r in results if r['has_duplicates'])
            f.write(f"\n汇总:\n")
            f.write(f"总文件数: {len(results)}\n")
            f.write(f"有重复标签的文件数: {files_with_duplicates}\n")
            f.write(f"无重复标签的文件数: {len(results) - files_with_duplicates}\n")
        
    except Exception as e:
        print(f"导出结果到文件时出错: {str(e)}")

def get_detailed_statistics(folder_path):
    """
    获取详细的统计信息
    """
    folder = Path(folder_path)
    json_files = list(folder.glob('*.json'))
    
    all_duplicates = {}
    total_duplicate_files = 0
    
    for json_file in json_files:
        has_duplicates, duplicates, _ = find_duplicate_labels(json_file)
        
        if has_duplicates:
            total_duplicate_files += 1
            for label, count in duplicates.items():
                if label not in all_duplicates:
                    all_duplicates[label] = {'count': 0, 'files': []}
                all_duplicates[label]['count'] += count
                all_duplicates[label]['files'].append(json_file.name)
    
    return all_duplicates, total_duplicate_files, len(json_files)

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='检查JSON文件中的重复标签')
    parser.add_argument('folder', help='包含JSON文件的文件夹路径')
    parser.add_argument('--output', '-o', help='输出结果文件路径（可选）')
    parser.add_argument('--stats', '-s', action='store_true', 
                       help='显示详细统计信息')
    
    args = parser.parse_args()
    
    # 基本检查
    check_duplicate_labels_in_folder(args.folder, args.output)
    
    # 详细统计
    if args.stats:
        print("\n" + "=" * 80)
        print("详细统计信息:")
        all_duplicates, total_duplicate_files, total_files = get_detailed_statistics(args.folder)
        
        if all_duplicates:
            print(f"\n所有重复标签的统计:")
            for label, info in all_duplicates.items():
                print(f"标签 '{label}': 在 {len(info['files'])} 个文件中重复出现")
                # 显示前3个文件示例
                sample_files = info['files'][:3]
                print(f"  示例文件: {', '.join(sample_files)}")
                if len(info['files']) > 3:
                    print(f"  等 {len(info['files'])} 个文件")
        else:
            print("未发现重复标签")