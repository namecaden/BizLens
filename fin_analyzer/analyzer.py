"""
金融分析器主入口
整合数据加载、处理和可视化功能
"""
import os
import pandas as pd
import numpy as np
from typing import Optional, Dict

from .data_loader import DataLoader
from .data_processor import DataProcessor
from .chart_generator import ChartGenerator
from .dashboard_generator import DashboardGenerator


class FinancialAnalyzer:
    """金融分析器主类"""

    def __init__(self, company_code: str, company_name: str = "",
                 data_dir: str = "company_data", output_dir: str = "output"):
        """
        初始化金融分析器

        :param company_code: 股票代码，如 "600900"
        :param company_name: 公司名称，如 "长江电力"
        :param data_dir: 数据根目录
        :param output_dir: 输出根目录
        """
        self.company_code = company_code
        self.company_name = company_name

        self.output_dir = os.path.join(output_dir, f"{company_code}_{company_name}")
        os.makedirs(self.output_dir, exist_ok=True)

        self.data_loader = DataLoader(company_code, company_name, data_dir)

        self._quarterly_data: Optional[pd.DataFrame] = None
        self._value_data: Optional[pd.DataFrame] = None
        self._benefit_data: Optional[pd.DataFrame] = None
        self._debt_data: Optional[pd.DataFrame] = None
        self._processor: Optional[DataProcessor] = None
        self._chart_gen: Optional[ChartGenerator] = None

    def load_data(self) -> 'FinancialAnalyzer':
        """加载所有数据"""
        print(f"\n{'='*60}")
        print(f"正在加载 {self.company_name} ({self.company_code}) 的数据...")
        print(f"{'='*60}")

        self._quarterly_data = self.data_loader.get_quarterly_data()
        print(f"✓ 季度财务数据: {len(self._quarterly_data)} 条记录")

        self._value_data = self.data_loader.load_value_data()
        print(f"✓ 股价数据: {len(self._value_data)} 条记录")

        self._benefit_data = self.data_loader.load_benefit_report()
        print(f"✓ 利润表数据: {len(self._benefit_data) if self._benefit_data is not None else 0} 条记录")

        self._debt_data = self.data_loader.load_debt_report()
        print(f"✓ 资产负债表数据: {len(self._debt_data) if self._debt_data is not None else 0} 条记录")

        self._processor = DataProcessor(self._quarterly_data, self._value_data)
        print("✓ 数据处理器初始化完成")

        self._chart_gen = ChartGenerator(self.output_dir)
        print("✓ 图表生成器初始化完成")

        return self

    def generate_all_charts(self, show: bool = False) -> list:
        """
        生成所有图表

        :param show: 是否立即显示图表（仅用于向后兼容，实际在生成过程中始终为False）
        :return: 生成的文件路径列表
        """
        print("\n正在生成分析图表...")

        generated_files = []

        # 生成过程中不显示图表，show参数只在最后打开HTML时使用
        display_during_generation = False

        df1 = self._processor.get_chart1_data()
        df2 = self._processor.get_chart2_data()
        self._processor.calculate_ttm('NetProfit')
        df3 = self._processor.get_chart3_data()
        df4 = self._processor.get_chart4_data()

        # 生成4个基础分析图表
        filepath = self._chart_gen.plot_revenue_cashflow(df1, self.company_name, show=display_during_generation)
        generated_files.append(filepath)
        print("✓ 营收与现金流分析")

        filepath = self._chart_gen.plot_profit_cash(df2, self.company_name, show=display_during_generation)
        generated_files.append(filepath)
        print("✓ 利润与现金分析")

        filepath = self._chart_gen.plot_market_performance(df3, self.company_name, show=display_during_generation)
        generated_files.append(filepath)
        print("✓ 市值与业绩分析")

        filepath = self._chart_gen.plot_pe_analysis_single(df4, self.company_name, show=display_during_generation)
        generated_files.append(filepath)
        print("✓ 市盈率分析")

        # 市销率分析
        df5 = self._processor.get_chart5_data()
        if not df5.empty and 'PS' in df5.columns and df5['PS'].notna().any():
            filepath = self._chart_gen.plot_ps_analysis(df5, self.company_name, show=display_during_generation)
            generated_files.append(filepath)
            print("✓ 市销率分析")

        # 成本分析
        df6 = self._processor.get_chart6_data(self._benefit_data)
        if not df6.empty:
            filepath = self._chart_gen.plot_cost_analysis(df6, self.company_name, show=display_during_generation)
            generated_files.append(filepath)
            print("✓ 成本分析")

        # 营收增长率
        growth_data = self._processor.calculate_growth_rate(years=5)
        if 'error' not in growth_data:
            filepath = self._chart_gen.plot_growth_rate(growth_data, self.company_name, show=display_during_generation)
            generated_files.append(filepath)
            print("✓ 营收增长率")

        # 主业现金流
        df7 = self._processor.get_chart7_data()
        if not df7.empty:
            filepath = self._chart_gen.plot_sales_cash_flow(df7, self.company_name, show=display_during_generation)
            generated_files.append(filepath)
            print("✓ 主业现金流")

        # 资产负债表详情
        balance_data = self._get_balance_sheet_data()
        if 'error' not in balance_data:
            filepath = self._chart_gen.plot_balance_sheet_detail(balance_data, self.company_name, show=display_during_generation)
            generated_files.append(filepath)
            print("✓ 资产负债表详情")

        # 资产负债表分类
        category_data = self._get_balance_sheet_categories()
        if 'error' not in category_data:
            filepath = self._chart_gen.plot_balance_sheet_category(category_data, self.company_name, show=display_during_generation)
            generated_files.append(filepath)
            print("✓ 资产负债表分类")

        # 生成交互式仪表盘
        dashboard_gen = DashboardGenerator(self.output_dir)
        dashboard_path = dashboard_gen.generate_dashboard(self.company_name, self.company_code)
        generated_files.append(dashboard_path)
        print("✓ 交互式仪表盘 (dashboard.html)")

        return generated_files

    def _get_balance_sheet_data(self) -> Dict:
        """获取最近一年资产负债表数据"""
        if self._debt_data is None or self._debt_data.empty:
            return {'error': 'No balance sheet data available'}

        df = self._debt_data.copy()

        # 检测数据格式：横向格式（第一列是指标名）vs 竖向格式（第一列是日期）
        first_cell = df.iloc[0, 0]
        is_horizontal = isinstance(first_cell, str) and ('科目' in first_cell or '指标' in first_cell)

        if is_horizontal:
            # 横向格式：第一列是指标名，其他列是日期
            # 找到最新日期（通常是第二列，即index=1）
            latest_date_col = None
            latest_date = None
            for col in df.columns[1:]:
                try:
                    date_val = pd.to_datetime(df.iloc[0][col])
                    if latest_date is None or date_val > latest_date:
                        latest_date = date_val
                        latest_date_col = col
                except:
                    continue

            if latest_date_col is None:
                return {'error': 'No valid date column found'}

            report_date = latest_date

            assets = {}
            liabilities = {}

            asset_keywords = ['现金', '存放', '拆出', '交易性', '衍生', '买入', '应收', '贷款', '垫款',
                             '可供出售', '持有至到期', '应收款项类', '长期股权', '投资性', '固定', '无形', '商誉',
                             '递延所得税', '其他资产', '资产合计']
            liability_keywords = ['借款', '存放', '拆入', '以公允价值计量', '衍生金融负债',
                                 '卖出回购', '吸收存款', '应付', '预计负债', '应付债券',
                                 '递延所得税负债', '合同负债', '其他负债', '负债合计']

            for idx, row in df.iterrows():
                if idx == 0:  # 跳过日期行
                    continue

                indicator = str(row.iloc[0])
                val = row[latest_date_col]

                if pd.notna(val):
                    val = pd.to_numeric(val, errors='coerce')
                    if isinstance(val, (int, float)) and val > 0:
                        indicator_clean = indicator.replace('(元)', '').replace('*', '').strip()
                        if any(kw in indicator for kw in asset_keywords):
                            assets[indicator_clean] = val
                        elif any(kw in indicator for kw in liability_keywords):
                            liabilities[indicator_clean] = val

            top_assets = dict(sorted(assets.items(), key=lambda x: x[1], reverse=True)[:10])
            top_liabilities = dict(sorted(liabilities.items(), key=lambda x: x[1], reverse=True)[:10])

            return {
                'date': report_date.strftime('%Y-%m-%d') if pd.notna(report_date) else '',
                'assets': top_assets,
                'liabilities': top_liabilities
            }
        else:
            # 竖向格式：第一列是日期
            date_col = df.columns[0]
            df[date_col] = pd.to_datetime(df[date_col], errors='coerce')
            df = df.sort_values(date_col, ascending=False)

            if df.empty:
                return {'error': 'No valid date data'}

            latest_row = df.iloc[0]
            report_date = latest_row[date_col]

            assets = {}
            liabilities = {}

            asset_keywords = ['现金', '存放', '拆出', '交易性', '衍生', '买入', '应收', '贷款', '垫款',
                             '可供出售', '持有至到期', '应收款项类', '长期股权', '投资性', '固定', '无形', '商誉',
                             '递延所得税', '其他资产']
            liability_keywords = ['借款', '存放', '拆入', '以公允价值计量', '衍生金融负债',
                                 '卖出回购', '吸收存款', '应付', '预计负债', '应付债券',
                                 '递延所得税负债', '合同负债', '其他负债']

            for col in df.columns:
                if col == date_col or pd.isna(latest_row[col]):
                    continue

                col_str = str(col)
                val = latest_row[col]

                if isinstance(val, (int, float)) and val > 0:
                    if any(kw in col_str for kw in asset_keywords):
                        assets[col_str.replace('(元)', '').strip()] = val
                    elif any(kw in col_str for kw in liability_keywords):
                        liabilities[col_str.replace('(元)', '').strip()] = val

            top_assets = dict(sorted(assets.items(), key=lambda x: x[1], reverse=True)[:10])
            top_liabilities = dict(sorted(liabilities.items(), key=lambda x: x[1], reverse=True)[:10])

            return {
                'date': report_date.strftime('%Y-%m-%d') if pd.notna(report_date) else '',
                'assets': top_assets,
                'liabilities': top_liabilities
            }

    def _get_balance_sheet_categories(self) -> Dict:
        """获取资产负债表分类数据（4大类）"""
        if self._debt_data is None or self._debt_data.empty:
            return {'error': 'No balance sheet data available'}

        df = self._debt_data.copy()
        date_col = df.columns[0]

        df[date_col] = pd.to_datetime(df[date_col], errors='coerce')
        df = df.sort_values(date_col, ascending=False)

        if df.empty:
            return {'error': 'No valid date data'}

        latest_row = df.iloc[0]
        report_date = latest_row[date_col]

        current_assets = {}
        non_current_assets = {}
        current_liabilities = {}
        non_current_liabilities = {}

        def get_val(row, keywords):
            for col in row.index:
                if any(kw in str(col) for kw in keywords):
                    val = row[col]
                    if isinstance(val, (int, float)) and val > 0 and pd.notna(val):
                        return val, col
            return 0, None

        current_asset_items = [
            (['现金', '存放中央银行'], '现金'),
            (['存放同业'], '存放同业'),
            (['拆出资金'], '拆出资金'),
            (['交易性金融资产'], '交易性金融资产'),
            (['衍生金融资产'], '衍生金融资产'),
            (['买入返售'], '买入返售'),
            (['应收利息'], '应收利息'),
            (['发放贷款'], '贷款及垫款'),
            (['其他流动', '其他资产'], '其他流动资产')
        ]

        for keywords, name in current_asset_items:
            val, col = get_val(latest_row, keywords)
            if val > 0:
                current_assets[name] = val

        non_current_asset_items = [
            (['长期股权投资'], '长期投资'),
            (['固定资产'], '固定资产'),
            (['无形资产'], '无形资产'),
            (['商誉'], '商誉'),
            (['可供出售'], '可供出售金融资产'),
            (['持有至到期'], '持有至到期投资'),
            (['投资性房地产'], '投资性房地产'),
            (['递延所得税资产'], '递延所得税资产'),
            (['其他非流动', '其他资产'], '其他非流动资产')
        ]

        for keywords, name in non_current_asset_items:
            val, col = get_val(latest_row, keywords)
            if val > 0:
                non_current_assets[name] = val

        current_liability_items = [
            (['向中央银行借款'], '向央行借款'),
            (['同业存放'], '同业存放'),
            (['拆入资金'], '拆入资金'),
            (['应付职工薪酬'], '应付职工薪酬'),
            (['应交税费'], '应交税费'),
            (['应付利息'], '应付利息'),
            (['预计负债'], '预计负债'),
            (['其他负债'], '其他流动负债'),
            (['吸收存款'], '吸收存款')
        ]

        for keywords, name in current_liability_items:
            val, col = get_val(latest_row, keywords)
            if val > 0:
                current_liabilities[name] = val

        non_current_liability_items = [
            (['应付债券'], '应付债券'),
            (['长期借款'], '长期借款'),
            (['递延所得税负债'], '递延所得税负债'),
            (['合同负债'], '合同负债'),
            (['其他非流动', '其他负债'], '其他非流动负债')
        ]

        for keywords, name in non_current_liability_items:
            val, col = get_val(latest_row, keywords)
            if val > 0:
                non_current_liabilities[name] = val

        return {
            'date': report_date.strftime('%Y-%m-%d') if pd.notna(report_date) else '',
            'current_assets': current_assets,
            'non_current_assets': non_current_assets,
            'current_liabilities': current_liabilities,
            'non_current_liabilities': non_current_liabilities
        }

    def run_full_analysis(self, show: bool = False) -> 'FinancialAnalyzer':
        """
        运行完整分析流程，生成所有图表

        :param show: 是否立即显示图表
        """
        if self._processor is None:
            self.load_data()

        print(f"\n{'='*60}")
        print(f"开始生成分析图表")
        print(f"{'='*60}")

        self.generate_all_charts(show=show)

        print(f"\n{'='*60}")
        print(f"分析完成！图表已保存到: {self.output_dir}")
        print(f"{'='*60}")

        return self

    def display_all_charts(self):
        """显示所有生成的图表"""
        if self._chart_gen:
            self._chart_gen.display_charts()

    def get_summary(self) -> dict:
        """获取数据摘要"""
        if self._quarterly_data is None:
            return {}

        latest = self._quarterly_data.iloc[0]

        return {
            'company_code': self.company_code,
            'company_name': self.company_name,
            'latest_date': latest['Date'].strftime('%Y-%m-%d') if 'Date' in latest else None,
            'latest_revenue': latest.get('Revenue'),
            'latest_net_profit': latest.get('NetProfit'),
            'data_points': len(self._quarterly_data),
        }
