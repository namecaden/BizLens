"""
金融分析器主入口
整合数据加载、处理和可视化功能
"""
import os
import pandas as pd
from typing import Optional

from .data_loader import DataLoader
from .data_processor import DataProcessor
from .chart_generator import ChartGenerator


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
        
        # 创建公司专属输出目录
        self.output_dir = os.path.join(output_dir, f"{company_code}_{company_name}")
        os.makedirs(self.output_dir, exist_ok=True)
        
        # 初始化数据加载器
        self.data_loader = DataLoader(company_code, company_name, data_dir)
        
        # 数据缓存
        self._quarterly_data: Optional[pd.DataFrame] = None
        self._value_data: Optional[pd.DataFrame] = None
        self._processor: Optional[DataProcessor] = None
        self._chart_gen: Optional[ChartGenerator] = None
    
    def load_data(self) -> 'FinancialAnalyzer':
        """加载所有数据"""
        print(f"\n{'='*60}")
        print(f"正在加载 {self.company_name} ({self.company_code}) 的数据...")
        print(f"{'='*60}")
        
        # 加载季度数据
        self._quarterly_data = self.data_loader.get_quarterly_data()
        print(f"✓ 季度财务数据: {len(self._quarterly_data)} 条记录")
        
        # 加载股价数据
        self._value_data = self.data_loader.load_value_data()
        print(f"✓ 股价数据: {len(self._value_data)} 条记录")
        
        # 初始化处理器
        self._processor = DataProcessor(self._quarterly_data, self._value_data)
        print("✓ 数据处理器初始化完成")
        
        # 初始化图表生成器
        self._chart_gen = ChartGenerator(self.output_dir)
        print("✓ 图表生成器初始化完成")
        
        return self
    
    def generate_all_charts(self, show: bool = False) -> str:
        """
        生成所有图表（在一个2x2布局中）

        :param show: 是否立即显示图表
        """
        print("\n正在生成分析图表...")

        # 准备所有数据
        df1 = self._processor.get_chart1_data()
        df2 = self._processor.get_chart2_data()

        # 确保已经计算了 TTM
        self._processor.calculate_ttm('NetProfit')
        df3 = self._processor.get_chart3_data()
        df4 = self._processor.get_chart4_data()

        # 生成合并图表
        return self._chart_gen.plot_all_charts(df1, df2, df3, df4, self.company_name, show=show)
    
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

        # 生成所有图表（在一个2x2布局中）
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
