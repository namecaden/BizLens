#!/usr/bin/env python3
"""
金融分析工具主程序

使用方法:
    python main.py --code 600900              # 生成图表(保存到文件)
    python main.py --code 600900 --show       # 生成并显示图表
    python main.py --show 600900               # 显示指定公司的图表
"""
import argparse
import sys
import os
import json
import glob

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fin_analyzer import FinancialAnalyzer


def load_stock_mapping():
    """加载股票代码到名称的映射"""
    mapping_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stock_mapping.json')
    if os.path.exists(mapping_file):
        with open(mapping_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def get_company_name(code: str, mapping: dict) -> str:
    """从映射中获取公司名称"""
    return mapping.get(code, "")


def find_latest_output():
    """查找最新生成的图表目录"""
    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')
    if not os.path.exists(output_dir):
        return None
    
    # 查找所有包含 all_charts.png 的目录
    dirs_with_charts = []
    for root, dirs, files in os.walk(output_dir):
        if 'all_charts.png' in files:
            mtime = os.path.getmtime(os.path.join(root, 'all_charts.png'))
            dirs_with_charts.append((mtime, root))
    
    if not dirs_with_charts:
        return None
    
    # 按修改时间排序，返回最新的
    dirs_with_charts.sort(reverse=True)
    return dirs_with_charts[0][1]


def find_output_by_code(code: str):
    """根据股票代码查找图表目录"""
    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')
    if not os.path.exists(output_dir):
        return None
    
    # 查找所有包含 all_charts.png 且目录名包含code的目录
    for root, dirs, files in os.walk(output_dir):
        if 'all_charts.png' in files and code in os.path.basename(root):
            return root
    
    return None


def display_chart(chart_path: str):
    """显示图表"""
    print(f"\n显示图表: {chart_path}")
    
    # 使用系统默认程序打开图片
    import subprocess
    import platform
    
    try:
        if platform.system() == 'Darwin':  # macOS
            subprocess.run(['open', chart_path])
        elif platform.system() == 'Linux':
            subprocess.run(['xdg-open', chart_path])
        elif platform.system() == 'Windows':
            subprocess.run(['start', '', chart_path], shell=True)
        else:
            print(f"无法自动打开图片，请手动查看: {chart_path}")
    except Exception as e:
        print(f"无法打开图片: {e}")
        print(f"请手动查看: {chart_path}")


def main():
    parser = argparse.ArgumentParser(description='金融数据分析工具')
    parser.add_argument('--code', type=str, default=None,
                       help='股票代码 (例如: 600900)')
    parser.add_argument('--name', type=str, default=None,
                       help='公司名称 (可选，默认从stock_mapping.json读取)')
    parser.add_argument('--data-dir', type=str, default='company_data',
                       help='数据目录 (默认: company_data)')
    parser.add_argument('--output-dir', type=str, default='output',
                       help='输出目录 (默认: output)')
    parser.add_argument('--show', nargs='?', const=True, default=False,
                       help='显示图表 (与--code一起使用则生成并显示，单独使用需指定股票代码，如: --show 600900)')

    args = parser.parse_args()

    print("\n" + "="*70)
    print(" "*20 + "金融数据分析工具")
    print("="*70)

    # 处理三种模式:
    # 1. --show 600900: 显示指定公司的图表
    # 2. --code 600900 --show: 生成并显示
    # 3. --code 600900 (无--show): 仅生成

    # 模式1: --show 带参数 (无 --code) → 显示指定公司的图表
    if args.show and args.show is not True and not args.code:
        # --show 600900 形式
        code_to_show = args.show
        chart_dir = find_output_by_code(code_to_show)
        if not chart_dir:
            print(f"错误: 未找到股票代码 {code_to_show} 的图表")
            print(f"请先生成图表: python main.py --code {code_to_show}")
            sys.exit(1)
        chart_path = os.path.join(chart_dir, 'all_charts.png')
        display_chart(chart_path)
        return

    # 模式1b: 只有 --show (无参数) → 报错，要求指定代码
    if args.show is True and not args.code:
        print("错误: 请指定股票代码")
        print("使用方法:")
        print("  python main.py --code 600900              # 生成图表")
        print("  python main.py --code 600900 --show       # 生成并显示图表")
        print("  python main.py --show 600900               # 显示图表")
        sys.exit(1)

    # 需要 --code
    if not args.code:
        print("错误: 请指定股票代码")
        print("使用方法:")
        print("  python main.py --code 600900              # 生成图表")
        print("  python main.py --code 600900 --show       # 生成并显示图表")
        print("  python main.py --show 600900               # 显示图表")
        sys.exit(1)

    # 加载股票映射，获取公司名称
    stock_mapping = load_stock_mapping()
    company_name = args.name if args.name else get_company_name(args.code, stock_mapping)
    
    if not company_name:
        print(f"警告: 未找到股票代码 {args.code} 的公司名称，将使用空名称")

    try:
        # 创建分析器实例
        analyzer = FinancialAnalyzer(
            company_code=args.code,
            company_name=company_name,
            data_dir=args.data_dir,
            output_dir=args.output_dir
        )

        # 运行完整分析
        # --show 时显示图表，否则只保存
        analyzer.load_data().run_full_analysis(show=args.show)

        print("\n" + "="*70)
        if args.show:
            print("分析完成！图表已显示")
        else:
            print("分析完成！图表已保存")
        print("="*70 + "\n")

    except FileNotFoundError as e:
        print(f"\n错误: 找不到数据文件 - {e}")
        print(f"请确保在 {args.data_dir}/{args.code}/ 目录下存在以下文件:")
        print(f"  - {args.code}_main_report.xls")
        print(f"  - {args.code}_cash_report.xls")
        print(f"  - {args.code}_value.xls")
        sys.exit(1)
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
