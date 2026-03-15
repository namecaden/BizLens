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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fin_analyzer import FinancialAnalyzer


def load_stock_mapping():
    mapping_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stock_mapping.json')
    if os.path.exists(mapping_file):
        with open(mapping_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def get_company_name(code: str, mapping: dict) -> str:
    return mapping.get(code, "")


def find_output_by_code(code: str):
    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')
    if not os.path.exists(output_dir):
        return None

    for root, dirs, files in os.walk(output_dir):
        if code in os.path.basename(root):
            return root

    return None


def open_file(file_path: str):
    print(f"\n打开文件: {file_path}")

    import subprocess
    import platform

    try:
        if platform.system() == 'Darwin':
            subprocess.run(['open', file_path])
        elif platform.system() == 'Linux':
            subprocess.run(['xdg-open', file_path])
        elif platform.system() == 'Windows':
            subprocess.run(['start', '', file_path], shell=True)
        else:
            print(f"无法自动打开文件，请手动查看: {file_path}")
    except Exception as e:
        print(f"无法打开文件: {e}")
        print(f"请手动查看: {file_path}")


def show_dashboard(code: str):
    output_dir = find_output_by_code(code)
    if not output_dir:
        print(f"错误: 未找到股票代码 {code} 的输出目录")
        print(f"请先生成图表: python main.py --code {code}")
        sys.exit(1)

    dashboard_path = os.path.join(output_dir, 'dashboard.html')
    if os.path.exists(dashboard_path):
        open_file(dashboard_path)
    else:
        chart_path = os.path.join(output_dir, 'all_charts.png')
        if os.path.exists(chart_path):
            open_file(chart_path)
        else:
            print(f"错误: 未找到 {code} 的图表文件")
            sys.exit(1)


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
                       help='显示仪表盘 (与--code一起使用则生成并显示，单独使用需指定股票代码，如: --show 600900)')

    args = parser.parse_args()

    print("\n" + "="*70)
    print(" "*20 + "金融数据分析工具")
    print("="*70)

    if args.show and args.show is not True and not args.code:
        code_to_show = args.show
        show_dashboard(code_to_show)
        return

    if args.show is True and not args.code:
        print("错误: 请指定股票代码")
        print("使用方法:")
        print("  python main.py --code 600900              # 生成图表")
        print("  python main.py --code 600900 --show       # 生成并显示仪表盘")
        print("  python main.py --show 600900               # 显示仪表盘")
        sys.exit(1)

    if not args.code:
        print("错误: 请指定股票代码")
        print("使用方法:")
        print("  python main.py --code 600900              # 生成图表")
        print("  python main.py --code 600900 --show       # 生成并显示仪表盘")
        print("  python main.py --show 600900               # 显示仪表盘")
        sys.exit(1)

    stock_mapping = load_stock_mapping()
    company_name = args.name if args.name else get_company_name(args.code, stock_mapping)

    if not company_name:
        print(f"警告: 未找到股票代码 {args.code} 的公司名称，将使用空名称")

    try:
        analyzer = FinancialAnalyzer(
            company_code=args.code,
            company_name=company_name,
            data_dir=args.data_dir,
            output_dir=args.output_dir
        )

        analyzer.load_data().run_full_analysis(show=args.show)

        print("\n" + "="*70)
        if args.show:
            print("分析完成！正在打开仪表盘...")
            show_dashboard(args.code)
        else:
            output_path = os.path.join(args.output_dir, f"{args.code}_{company_name}")
            dashboard_path = os.path.join(output_path, 'dashboard.html')
            print(f"分析完成！图表已保存到: {output_path}")
            print(f"仪表盘文件: {dashboard_path}")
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
