import json
import os
from pathlib import Path
import sys
from typing import List, Dict, Any, Optional
import shutil
from datetime import datetime

def backup_json_files(folder_path: Path, backup_dir: Optional[Path] = None) -> Path:
    """
    备份原始JSON文件
    
    Args:
        folder_path: 源文件夹路径
        backup_dir: 备份目录路径，如果为None则自动创建
        
    Returns:
        备份目录路径
    """
    if backup_dir is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = folder_path / f"backup_{timestamp}"
    
    backup_dir.mkdir(parents=True, exist_ok=True)
    
    json_files = list(folder_path.glob("*.json"))
    
    for json_file in json_files:
        backup_file = backup_dir / json_file.name
        shutil.copy2(json_file, backup_file)
    
    print(f"✓ 已备份 {len(json_files)} 个JSON文件到: {backup_dir}")
    return backup_dir

def rename_labels_in_file(json_path: Path, old_label: str, new_label: str) -> Dict[str, Any]:
    """
    在单个JSON文件中重命名标签
    
    Args:
        json_path: JSON文件路径
        old_label: 旧标签名
        new_label: 新标签名
        
    Returns:
        包含修改统计信息的字典
    """
    result = {
        'file': json_path.name,
        'old_label': old_label,
        'new_label': new_label,
        'changed_count': 0,
        'total_labels': 0,
        'error': None
    }
    
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 统计信息
        total_changed = 0
        
        # 检查并重命名标签
        if 'shapes' in data:
            for shape in data['shapes']:
                if 'label' in shape:
                    result['total_labels'] += 1
                    if shape['label'] == old_label:
                        shape['label'] = new_label
                        total_changed += 1
        
        result['changed_count'] = total_changed
        
        # 如果进行了修改，保存文件
        if total_changed > 0:
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
    
    except Exception as e:
        result['error'] = str(e)
        print(f"✗ 处理文件 {json_path.name} 时出错: {str(e)}")
    
    return result

def rename_labels_in_folder(folder_path: str, old_label: str, new_label: str, 
                           backup: bool = True, skip_backup: bool = False) -> None:
    """
    在文件夹中批量重命名标签
    
    Args:
        folder_path: 包含JSON文件的文件夹路径
        old_label: 旧标签名
        new_label: 新标签名
        backup: 是否创建备份
        skip_backup: 是否跳过备份确认
    """
    folder = Path(folder_path)
    
    if not folder.exists():
        print(f"错误: 文件夹 {folder_path} 不存在")
        return
    
    json_files = list(folder.glob("*.json"))
    
    if not json_files:
        print(f"在文件夹 {folder_path} 中未找到JSON文件")
        return
    
    print(f"找到 {len(json_files)} 个JSON文件")
    print(f"将重命名标签: '{old_label}' -> '{new_label}'")
    print("=" * 80)
    
    # 备份确认
    if backup and not skip_backup:
        backup_dir = None
        response = input("是否要备份原始文件? (y/n): ").strip().lower()
        if response in ['y', 'yes', '是']:
            backup_dir = backup_json_files(folder)
            print(f"备份已创建: {backup_dir}")
        elif response in ['n', 'no', '否']:
            print("⚠ 警告: 跳过备份，原始文件将被直接修改")
        else:
            print("输入无效，跳过备份")
    elif backup and skip_backup:
        backup_dir = backup_json_files(folder)
        print(f"备份已创建: {backup_dir}")
    
    # 确认修改
    print(f"\n确认将标签 '{old_label}' 重命名为 '{new_label}'")
    confirm = input("是否继续? (y/n): ").strip().lower()
    if confirm not in ['y', 'yes', '是']:
        print("操作已取消")
        return
    
    # 批量处理文件
    print("\n开始处理文件...")
    print("-" * 80)
    
    results = []
    total_changed = 0
    total_files_with_changes = 0
    
    for json_file in json_files:
        result = rename_labels_in_file(json_file, old_label, new_label)
        results.append(result)
        
        if result['error']:
            print(f"✗ {result['file']}: 错误 - {result['error']}")
        elif result['changed_count'] > 0:
            total_changed += result['changed_count']
            total_files_with_changes += 1
            print(f"✓ {result['file']}: 修改了 {result['changed_count']} 个标签")
        else:
            print(f"○ {result['file']}: 未找到标签 '{old_label}'")
    
    # 显示统计结果
    print("-" * 80)
    print("\n处理完成! 统计结果:")
    print(f"处理文件总数: {len(json_files)}")
    print(f"有修改的文件数: {total_files_with_changes}")
    print(f"标签修改总数: {total_changed}")
    print(f"标签 '{old_label}' -> '{new_label}'")
    
    if total_files_with_changes > 0:
        print("\n修改的文件:")
        for result in results:
            if result['changed_count'] > 0:
                print(f"  {result['file']}: {result['changed_count']} 个标签被修改")
    
    # 生成报告文件
    generate_report(results, folder, old_label, new_label)

def generate_report(results: List[Dict], folder: Path, old_label: str, new_label: str) -> None:
    """生成处理报告"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_file = folder / f"rename_report_{timestamp}.txt"
    
    try:
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write("JSON文件标签重命名报告\n")
            f.write("=" * 60 + "\n\n")
            f.write(f"处理时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"处理文件夹: {folder}\n")
            f.write(f"重命名: '{old_label}' -> '{new_label}'\n")
            f.write("-" * 60 + "\n\n")
            
            # 按修改数量排序
            sorted_results = sorted(results, key=lambda x: x['changed_count'], reverse=True)
            
            files_with_changes = [r for r in sorted_results if r['changed_count'] > 0]
            files_without_changes = [r for r in sorted_results if r['changed_count'] == 0 and not r.get('error')]
            files_with_errors = [r for r in sorted_results if r.get('error')]
            
            # 有修改的文件
            if files_with_changes:
                f.write("有修改的文件:\n")
                f.write("-" * 40 + "\n")
                for result in files_with_changes:
                    f.write(f"{result['file']}: 修改了 {result['changed_count']} 个标签\n")
                f.write("\n")
            
            # 无修改的文件
            if files_without_changes:
                f.write("无修改的文件 (未找到指定标签):\n")
                f.write("-" * 40 + "\n")
                for result in filesero:
                    f.write(f"{result['file']}\n")
                f.write("\n")
            
            # 出错的文件
            if files_with_errors:
                f.write("出错的文件:\n")
                f.write("-" * 40 + "\n")
                for result in files_with_errors:
                    f.write(f"{result['file']}: {result['error']}\n")
                f.write("\n")
            
            # 汇总统计
            f.write("汇总统计:\n")
            f.write("-" * 40 + "\n")
            f.write(f"处理文件总数: {len(results)}\n")
            f.write(f"有修改的文件数: {len(files_with_changes)}\n")
            f.write(f"无修改的文件数: {len(files_without_changes)}\n")
            f.write(f"出错的文件数: {len(files_with_errors)}\n")
            f.write(f"标签修改总数: {sum(r['changed_count'] for r in results)}\n")
        
        print(f"\n详细报告已生成: {report_file}")
        
    except Exception as e:
        print(f"生成报告时出错: {str(e)}")

def batch_rename_multiple_labels(folder_path: str, rename_mapping: Dict[str, str]) -> None:
    """
    批量重命名多个标签
    
    Args:
        folder_path: 文件夹路径
        rename_mapping: 重命名映射字典 {旧标签: 新标签}
    """
    print("批量重命名多个标签")
    print("重命名映射:")
    for old_label, new_label in rename_mapping.items():
        print(f"  '{old_label}' -> '{new_label}'")
    print("=" * 80)
    
    confirm = input("确认执行批量重命名? (y/n): ").strip().lower()
    if confirm not in ['y', 'yes', '是']:
        print("操作已取消")
        return
    
    # 备份
    folder = Path(folder_path)
    backup_dir = backup_json_files(folder)
    
    # 逐个重命名
    for old_label, new_label in rename_mapping.items():
        print(f"\n处理标签: '{old_label}' -> '{new_label}'")
        print("-" * 40)
        
        json_files = list(folder.glob("*.json"))
        total_changed = 0
        
        for json_file in json_files:
            result = rename_labels_in_file(json_file, old_label, new_label)
            if result['changed_count'] > 0:
                total_changed += result['changed_count']
                print(f"  {json_file.name}: 修改了 {result['changed_count']} 个标签")
        
        print(f"  总计修改: {total_changed} 个标签")
    
    print(f"\n批量重命名完成!")
    print(f"原始文件已备份到: {backup_dir}")

def get_unique_labels_from_folder(folder_path: str) -> None:
    """
    获取文件夹中所有JSON文件的唯一标签列表
    """
    folder = Path(folder_path)
    json_files = list(folder.glob("*.json"))
    
    if not json_files:
        print("未找到JSON文件")
        return
    
    unique_labels = set()
    
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if 'shapes' in data:
                for shape in data['shapes']:
                    if 'label' in shape:
                        unique_labels.add(shape['label'])
        
        except Exception as e:
            print(f"读取文件 {json_file.name} 时出错: {str(e)}")
    
    if unique_labels:
        print(f"\n文件夹 {folder} 中的所有唯一标签:")
        print("-" * 40)
        for i, label in enumerate(sorted(unique_labels), 1):
            print(f"{i:2d}. {label}")
        print(f"总计: {len(unique_labels)} 个唯一标签")
    else:
        print("未找到标签")

def interactive_mode():
    """交互式模式"""
    print("JSON文件标签重命名工具")
    print("=" * 60)
    
    # 获取文件夹路径
    while True:
        folder_path = input("请输入JSON文件所在文件夹路径: ").strip()
        folder = Path(folder_path)
        
        if not folder.exists():
            print(f"错误: 文件夹 '{folder_path}' 不存在")
            continue
        
        json_files = list(folder.glob("*.json"))
        if not json_files:
            print(f"警告: 文件夹 '{folder_path}' 中没有JSON文件")
            continue
        
        print(f"找到 {len(json_files)} 个JSON文件")
        break
    
    # 显示当前标签
    show_labels = input("是否显示当前所有标签? (y/n): ").strip().lower()
    if show_labels in ['y', 'yes', '是']:
        get_unique_labels_from_folder(folder_path)
        print()
    
    # 选择操作模式
    print("请选择操作模式:")
    print("1. 重命名单个标签")
    print("2. 批量重命名多个标签")
    
    mode = input("请选择 (1/2): ").strip()
    
    if mode == '1':
        # 单个标签重命名
        old_label = input("请输入要重命名的标签名: ").strip()
        new_label = input("请输入新的标签名: ").strip()
        
        if not old_label or not new_label:
            print("标签名不能为空")
            return
        
        if old_label == new_label:
            print("旧标签和新标签相同，无需修改")
            return
        
        # 确认
        print(f"\n确认: 将标签 '{old_label}' 重命名为 '{new_label}'")
        print(f"在文件夹: {folder_path}")
        
        rename_labels_in_folder(folder_path, old_label, new_label, backup=True, skip_backup=False)
    
    elif mode == '2':
        # 批量重命名多个标签
        rename_mapping = {}
        print("\n批量重命名多个标签 (输入空行结束)")
        
        while True:
            old_label = input("请输入要重命名的标签名 (或直接回车结束): ").strip()
            if not old_label:
                break
            
            new_label = input(f"请输入 '{old_label}' 的新名称: ").strip()
            if not new_label:
                print("新标签名不能为空")
                continue
            
            rename_mapping[old_label] = new_label
        
        if rename_mapping:
            batch_rename_multiple_labels(folder_path, rename_mapping)
        else:
            print("未输入任何重命名映射")
    
    else:
        print("无效的选择")

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='批量重命名JSON文件中的标签')
    subparsers = parser.add_subparsers(dest='command', help='命令')
    
    # 单个标签重命名命令
    rename_parser = subparsers.add_parser('rename', help='重命名单个标签')
    rename_parser.add_argument('folder', help='JSON文件所在文件夹路径')
    rename_parser.add_argument('old_label', help='旧标签名')
    rename_parser.add_argument('new_label', help='新标签名')
    rename_parser.add_argument('--no-backup', action='store_true', 
                              help='跳过备份')
    rename_parser.add_argument('--skip-confirm', action='store_true',
                              help='跳过确认提示')
    
    # 查看标签命令
    labels_parser = subparsers.add_parser('list', help='列出所有唯一标签')
    labels_parser.add_argument('folder', help='JSON文件所在文件夹路径')
    
    # 交互模式
    subparsers.add_parser('interactive', help='交互式模式')
    
    # 多个标签重命名命令
    batch_parser = subparsers.add_parser('batch', help='批量重命名多个标签')
    batch_parser.add_argument('folder', help='JSON文件所在文件夹路径')
    batch_parser.add_argument('--mapping', type=str, nargs='+',
                             help='重命名映射，格式: 旧标签:新标签')
    
    args = parser.parse_args()
    
    if args.command == 'rename':
        rename_labels_in_folder(
            args.folder, 
            args.old_label, 
            args.new_label,
            backup=not args.no_backup,
            skip_backup=args.skip_confirm
        )
    
    elif args.command == 'list':
        get_unique_labels_from_folder(args.folder)
    
    elif args.command == 'interactive':
        interactive_mode()
    
    elif args.command == 'batch':
        if args.mapping:
            rename_mapping = {}
            for mapping in args.mapping:
                if ':' in mapping:
                    old, new = mapping.split(':', 1)
                    rename_mapping[old.strip()] = new.strip()
            
            if rename_mapping:
                batch_rename_multiple_labels(args.folder, rename_mapping)
            else:
                print("无效的重命名映射格式")
        else:
            print("请使用 --mapping 参数指定重命名映射")
    
    else:
        # 如果没有参数，显示帮助
        parser.print_help()
        print("\n示例:")
        print("  1. 重命名单个标签: python script.py rename ./data 旧标签 新标签")
        print("  2. 列出所有标签: python script.py list ./data")
        print("  3. 批量重命名: python script.py batch ./data --mapping 标签1:新标签1 标签2:新标签2")
        print("  4. 交互模式: python script.py interactive")

if __name__ == "__main__":
    main()