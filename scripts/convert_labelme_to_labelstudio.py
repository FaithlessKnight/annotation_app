import json
import uuid
from pathlib import Path
import shutil
from typing import List, Dict, Any, Optional
import concurrent.futures
from datetime import datetime, timezone
import random

class LabelMeToLabelStudioConverter:
    def __init__(self):
        self.processed_count = 0
        self.error_count = 0
        self.error_files = []
        self.tasks = []
        self.annotation_counter = 10000

    def _generate_id(self):
        self.annotation_counter += 1
        return self.annotation_counter

    def _find_image_file(self, json_file: Path, image_filename: str) -> Optional[Path]:
        """尝试在多个可能位置查找图片文件"""
        possible_locations = [
            json_file.parent / image_filename,          # 同级目录
            json_file.parent.parent / image_filename,   # 上一级目录
            json_file.parent.parent.parent / image_filename,  # 上两级目录
            Path(image_filename),                      # 绝对路径或当前目录
        ]
        
        # 添加从JSON记录的原始路径
        with open(json_file, 'r', encoding='utf-8') as f:
            labelme_data = json.load(f)
            if 'imagePath' in labelme_data:
                original_path = Path(labelme_data['imagePath'])
                if original_path.is_absolute():
                    possible_locations.append(original_path)
                else:
                    possible_locations.append(json_file.parent / original_path)
        
        # 检查每个可能的路径
        checked_paths = set()
        for path in possible_locations:
            try:
                canonical_path = path.resolve()
                if canonical_path not in checked_paths and canonical_path.exists():
                    return canonical_path
                checked_paths.add(canonical_path)
            except (OSError, RuntimeError):
                continue
        return None

    def _convert_shape(self, shape: Dict[str, Any], img_width: int, img_height: int) -> Dict[str, Any]:
        """转换单个标注形状为标准Label Studio格式"""
        shape_type = shape["shape_type"].lower()
        label = shape["label"]
        
        # 基础结构
        result = {
            "original_width": img_width,
            "original_height": img_height,
            "image_rotation": 0,
            "id": str(uuid.uuid4()),
            "from_name": "label",
            "to_name": "image",
            "origin": "manual"
        }

        # 处理不同类型
        if shape_type == "rectangle":
            points = shape["points"]
            x1, y1 = points[0]
            x2, y2 = points[1]
            result.update({
                "type": "rectanglelabels",
                "value": {
                    "x": min(x1, x2) / img_width * 100,  # 转换为百分比
                    "y": min(y1, y2) / img_height * 100,
                    "width": abs(x2 - x1) / img_width * 100,
                    "height": abs(y2 - y1) / img_height * 100,
                    "rotation": 0,
                    "rectanglelabels": [label]
                }
            })
        elif shape_type in ["polygon", "linestrip", "line"]:
            result.update({
                "type": "polygonlabels",
                "value": {
                    "points": [
                        [x / img_width * 100, y / img_height * 100]  # 转换为百分比
                        for x, y in shape["points"]
                    ],
                    "closed": shape_type != "line",
                    "polygonlabels": [label]
                }
            })
        elif shape_type == "point":
            result.update({
                "type": "keypointlabels",
                "value": {
                    "x": shape["points"][0][0] / img_width * 100,  # 转换为百分比
                    "y": shape["points"][0][1] / img_height * 100,
                    "width": 1,
                    "keypointlabels": [label]
                }
            })
        elif shape_type == "circle":
            center_x, center_y = shape["points"][0]
            radius_x = abs(shape["points"][1][0] - center_x)
            radius_y = abs(shape["points"][1][1] - center_y)
            result.update({
                "type": "ellipselabels",
                "value": {
                    "x": (center_x - radius_x) / img_width * 100,  # 转换为百分比
                    "y": (center_y - radius_y) / img_height * 100,
                    "width": radius_x * 2 / img_width * 100,
                    "height": radius_y * 2 / img_height * 100,
                    "rotation": 0,
                    "ellipselabels": [label]
                }
            })
        
        return result

    def _create_annotation(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """创建完整的annotation结构"""
        now = datetime.now(timezone.utc).isoformat()
        return {
            "id": self._generate_id(),
            "result": results,
            "created_username": "2374807488@qq.com, 1",
            "created_ago": "0 minutes",
            "completed_by": {
                "id": 1,
                "email": "2374807488@qq.com",
                "initials": "23"
            },
            "was_cancelled": False,  # 修正为正确的大小写
            "ground_truth": False,   # 修正为正确的大小写
            "created_at": now,
            "updated_at": now,
            "lead_time": 0,
            "task": None,
            "project": None
        }

    def _process_single_file(self, json_file: Path, images_dir: Path) -> bool:
        """处理单个JSON文件"""
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                labelme_data = json.load(f)
            
            image_filename = Path(labelme_data['imagePath']).name
            image_source = self._find_image_file(json_file, image_filename)
            
            if not image_source:
                raise FileNotFoundError(
                    f"无法找到图片 {image_filename}\n"
                    f"尝试路径:\n"
                    f"- 同级目录: {json_file.parent / image_filename}\n"
                    f"- 上一级目录: {json_file.parent.parent / image_filename}\n"
                    f"- JSON记录路径: {labelme_data['imagePath']}"
                )
            
            # 复制图片到输出目录
            dest_image = images_dir / image_filename
            if not dest_image.exists():
                shutil.copy2(image_source, dest_image)
            
            # 获取图片尺寸
            img_width = labelme_data.get('imageWidth', 1000)
            img_height = labelme_data.get('imageHeight', 1000)
            
            # 构建任务数据
            task = {
                "id": self._generate_id(),
                "data": {
                    "image": f"/data/local-files/?d={dest_image}"  # 仅使用文件名
                },
                "annotations": [],
                "predictions": []
            }
            
            # 转换所有形状标注
            results = []
            for shape in labelme_data.get('shapes', []):
                results.append(self._convert_shape(shape, img_width, img_height))
            
            if results:
                task["annotations"].append(self._create_annotation(results))
            
            self.tasks.append(task)
            return True
        
        except Exception as e:
            self.error_files.append({
                "file": str(json_file),
                "error": str(e)
            })
            return False

    def convert_folder(
        self, 
        input_dir: str, 
        output_dir: str, 
        max_workers: int = 4
    ) -> Dict[str, Any]:
        """
        转换整个目录下的LabelMe文件
        :param input_dir: 包含LabelMe JSON文件的目录
        :param output_dir: 输出目录
        :param max_workers: 并行线程数
        :return: 转换报告
        """
        input_path = Path(input_dir)
        output_path = Path(output_dir)
        
        # 创建输出目录结构
        output_path.mkdir(parents=True, exist_ok=True)
        images_dir = output_path / "images"
        images_dir.mkdir(exist_ok=True)
        
        if not input_path.exists():
            raise FileNotFoundError(f"输入目录不存在: {input_dir}")
        
        # 获取所有JSON文件
        json_files = list(input_path.glob("*.json"))
        if not json_files:
            return {
                "status": "skipped",
                "message": "未找到JSON文件"
            }
        
        # 并行处理
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(self._process_single_file, json_file, images_dir)
                for json_file in json_files
            ]
            
            for future in concurrent.futures.as_completed(futures):
                if future.result():
                    self.processed_count += 1
                else:
                    self.error_count += 1
        
        # 保存结果
        output_file = output_path / "label_studio_tasks.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(self.tasks, f, indent=2, ensure_ascii=False)
        
        # 生成报告
        report = {
            "status": "completed",
            "processed_files": self.processed_count,
            "error_files": self.error_count,
            "error_list": self.error_files,
            "output_file": str(output_file),
            "images_dir": str(images_dir),
            "total_files": len(json_files)
        }
        
        report_file = output_path / "conversion_report.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)
        
        return report

def main():
    print("LabelMe 到 Label Studio 转换工具")
    print("=" * 40)
    
    input_dir = input("输入目录（包含LabelMe JSON文件）: ").strip()
    output_dir = input("输出目录: ").strip()
    threads = input("并行线程数（默认4）: ").strip() or "4"
    
    try:
        converter = LabelMeToLabelStudioConverter()
        report = converter.convert_folder(
            input_dir,
            output_dir,
            max_workers=int(threads)
        )
        
        print("\n转换完成!")
        print(f"文件总数: {report['total_files']}")
        print(f"成功处理: {report['processed_files']}")
        print(f"失败: {report['error_files']}")
        print(f"\n输出文件: {report['output_file']}")
        print(f"图片目录: {report['images_dir']}")
        
        if report["error_files"] > 0:
            print("\n错误详情:")
            for error in report["error_list"]:
                print(f"- 文件: {error['file']}")
                print(f"  错误: {error['error']}\n")
    
    except Exception as e:
        print(f"\n发生错误: {str(e)}")

if __name__ == "__main__":
    main()