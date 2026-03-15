"""
金融数据可视化模块
支持双轴图表、统计线、中文显示等功能
"""
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.figure import Figure
import matplotlib.font_manager as fm
import numpy as np
import os
from typing import Optional, List, Tuple
from datetime import datetime

# 设置中文字体 - 使用系统可用的CJK字体
plt.rcParams['font.family'] = ['Noto Sans CJK JP', 'Droid Sans Fallback', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


class ChartGenerator:
    """金融图表生成器"""
    
    def __init__(self, output_dir: str = "output"):
        """
        初始化图表生成器
        
        :param output_dir: 输出目录
        """
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        
        # 存储生成的图表文件路径
        self.generated_files: List[str] = []
    
    def _save_and_show(self, fig: Figure, filename: str) -> str:
        """保存图表并记录路径"""
        filepath = os.path.join(self.output_dir, filename)
        fig.savefig(filepath, dpi=150, bbox_inches='tight', facecolor='white')
        self.generated_files.append(filepath)
        print(f"Chart saved: {filepath}")
        return filepath
    
    def plot_all_charts(self, df1: pd.DataFrame, df2: pd.DataFrame,
                       df3: pd.DataFrame, df4: pd.DataFrame,
                       company_name: str = "", show: bool = False) -> str:
        """
        在一个2x2布局中绘制所有4个图表

        :param df1: 图表1数据 (Revenue, OperatingCashFlow)
        :param df2: 图表2数据 (NetProfit, CashNetChange)
        :param df3: 图表3数据 (MarketCap, NetProfit_TTM)
        :param df4: 图表4数据 (PE, PE_Mean, PE_Upper, PE_Lower)
        :param company_name: 公司名称
        :param show: 是否立即显示图表
        :return: 保存的文件路径
        """
        # 创建2x2的子图布局
        fig = plt.figure(figsize=(20, 16))

        # 设置总标题
        main_title = f"{company_name} 财务分析图表" if company_name else "财务分析图表"
        fig.suptitle(main_title, fontsize=20, fontweight='bold', y=0.98)

        # 图表1: 营收与现金流 (左上)
        self._plot_revenue_cashflow_subplot(fig, df1, 221)

        # 图表2: 净利润与现金净额 (右上)
        self._plot_profit_cash_subplot(fig, df2, 222)

        # 图表3: 市值与业绩TTM (左下)
        self._plot_market_performance_subplot(fig, df3, 223)

        # 图表4: 市盈率分析 (右下)
        self._plot_pe_analysis_subplot(fig, df4, 224)

        # 调整布局 - 增加子图间距避免文字干涉
        plt.tight_layout(rect=(0, 0, 1, 0.96), h_pad=3.0, w_pad=3.0)  # 为总标题留出空间，增加水平和垂直间距

        filepath = self._save_and_show(fig, 'all_charts.png')

        # 如果show为True，尝试显示图表
        if show:
            try:
                # 检查是否有图形环境
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
                else:
                    print("提示: 当前环境不支持图形显示，图表已保存到文件")
            except Exception as e:
                print(f"提示: 无法显示图表 ({e})，图表已保存到文件")

        plt.close(fig)
        return filepath
    
    def _plot_revenue_cashflow_subplot(self, fig: Figure, df: pd.DataFrame, position: int):
        """图表1子图: 总营收TTM和主营业务现金流TTM"""
        ax1 = fig.add_subplot(position)

        dates = pd.to_datetime(df['Date'])

        # 左轴：营收TTM柱状图
        color1 = '#2E86AB'
        ax1.bar(dates, df['Revenue_TTM']/1e8, alpha=0.7, color=color1, label='营业总收入TTM', width=50)
        ax1.set_ylabel('营业总收入TTM(亿元)', color=color1, fontsize=10)
        ax1.tick_params(axis='y', labelcolor=color1, labelsize=8)
        ax1.grid(True, alpha=0.3, linestyle='--')

        # 右轴：现金流TTM折线
        ax2 = ax1.twinx()
        color2 = '#A23B72'
        ax2.plot(dates, df['OperatingCashFlow_TTM']/1e8, color=color2,
                marker='o', linewidth=1.5, markersize=4, label='经营现金流TTM')
        ax2.set_ylabel('经营现金流TTM(亿元)', color=color2, fontsize=10)
        ax2.tick_params(axis='y', labelcolor=color2, labelsize=8)

        # 标题
        ax1.set_title('营收与主营业务现金流(TTM)', fontsize=12, fontweight='bold', pad=10)

        # 图例
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=8)

        # 格式化x轴 - 减少刻度密度避免重叠
        ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax1.xaxis.set_major_locator(mdates.YearLocator(2))  # 每2年一个刻度
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=30, ha='right')
        
        # 添加数据来源标注（在x轴下方，不与标题干涉）
        source_text = "数据来源: main_report(营业总收入) | cash_report(经营活动现金流)"
        ax1.text(0.5, -0.15, source_text, transform=ax1.transAxes,
                fontsize=8, ha='center', va='top', style='italic', color='gray')
    
    def _plot_profit_cash_subplot(self, fig: Figure, df: pd.DataFrame, position: int):
        """图表2子图: 净利润TTM和现金净额TTM"""
        ax1 = fig.add_subplot(position)

        dates = pd.to_datetime(df['Date'])

        # 左轴：净利润TTM柱状图
        color1 = '#28A745'
        ax1.bar(dates, df['NetProfit_TTM']/1e8, alpha=0.7, color=color1, label='净利润TTM', width=50)
        ax1.set_ylabel('净利润TTM(亿元)', color=color1, fontsize=10)
        ax1.tick_params(axis='y', labelcolor=color1, labelsize=8)
        ax1.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)
        ax1.grid(True, alpha=0.3, linestyle='--')

        # 右轴：现金净额TTM折线
        ax2 = ax1.twinx()
        color2 = '#DC3545'
        ax2.plot(dates, df['CashNetChange_TTM']/1e8, color=color2,
                marker='s', linewidth=1.5, markersize=4, label='现金净额TTM')
        ax2.set_ylabel('现金净额TTM(亿元)', color=color2, fontsize=10)
        ax2.tick_params(axis='y', labelcolor=color2, labelsize=8)
        ax2.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)

        # 标题
        ax1.set_title('净利润与现金净增加额(TTM)', fontsize=12, fontweight='bold', pad=10)

        # 图例
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=8)

        # 格式化x轴
        ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax1.xaxis.set_major_locator(mdates.YearLocator(2))
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=30, ha='right')
        
        # 添加数据来源标注（在x轴下方，不与标题干涉）
        source_text = "数据来源: main_report(净利润) | cash_report(现金净增加额)"
        ax1.text(0.5, -0.15, source_text, transform=ax1.transAxes,
                fontsize=8, ha='center', va='top', style='italic', color='gray')
    
    def _plot_market_performance_subplot(self, fig: Figure, df: pd.DataFrame, position: int):
        """图表3子图: 市值和营收TTM走势"""
        ax1 = fig.add_subplot(position)

        dates = pd.to_datetime(df['Date'])

        # 左轴：市值
        color1 = '#0066CC'
        ax1.fill_between(dates, df['MarketCap']/1e8, alpha=0.3, color=color1)
        ax1.plot(dates, df['MarketCap']/1e8, color=color1, linewidth=1, label='市值')
        ax1.set_ylabel('市值(亿元)', color=color1, fontsize=10)
        ax1.tick_params(axis='y', labelcolor=color1, labelsize=8)
        ax1.grid(True, alpha=0.3, linestyle='--')

        # 右轴：营收TTM（业绩）
        ax2 = ax1.twinx()
        color2 = '#FF6600'
        ax2.plot(dates, df['Revenue_TTM']/1e8, color=color2,
                linewidth=2, label='营收TTM', linestyle='--')
        ax2.set_ylabel('营收TTM(亿元)', color=color2, fontsize=10)
        ax2.tick_params(axis='y', labelcolor=color2, labelsize=8)

        # 标题
        ax1.set_title('市值与营收走势(TTM)', fontsize=12, fontweight='bold', pad=10)

        # 图例
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=8)

        # 格式化x轴 - 使用年份
        ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax1.xaxis.set_major_locator(mdates.YearLocator(1))
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=30, ha='right')
        
        # 添加数据来源标注（在x轴下方，不与标题干涉）
        source_text = "数据来源: value(市值=总股本×收盘价) | main_report(营收)"
        ax1.text(0.5, -0.15, source_text, transform=ax1.transAxes,
                fontsize=8, ha='center', va='top', style='italic', color='gray')
    
    def _plot_pe_analysis_subplot(self, fig: Figure, df: pd.DataFrame, position: int):
        """图表4子图: 市盈率分析"""
        ax = fig.add_subplot(position)
        
        dates = pd.to_datetime(df['Date'])
        
        # 绘制PE线
        ax.plot(dates, df['PE'], color='#2E86AB', linewidth=1, label='市盈率(PE)', alpha=0.8)
        
        # 绘制平均线
        ax.plot(dates, df['PE_Mean'], color='#28A745', linewidth=2, 
                linestyle='--', label='平均值')
        
        # 绘制标准差线
        ax.plot(dates, df['PE_Upper'], color='#DC3545', linewidth=1.5, 
                linestyle=':', label='均值+1σ')
        ax.plot(dates, df['PE_Lower'], color='#DC3545', linewidth=1.5, 
                linestyle=':', label='均值-1σ')
        
        # 填充标准差区域
        ax.fill_between(dates, df['PE_Lower'], df['PE_Upper'], alpha=0.1, color='gray')
        
        # 设置标签
        ax.set_ylabel('市盈率(PE)', fontsize=10)
        ax.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)
        ax.grid(True, alpha=0.3, linestyle='--')
        ax.tick_params(axis='both', labelsize=8)
        
        # 标题
        ax.set_title('市盈率分析', fontsize=12, fontweight='bold', pad=10)

        # 图例
        ax.legend(loc='upper right', fontsize=8)

        # 格式化x轴
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax.xaxis.set_major_locator(mdates.YearLocator(1))
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=30, ha='right')
        
        # 添加数据来源标注（在x轴下方，不与标题干涉）
        source_text = "数据来源: value(市值) | main_report(净利润TTM) | PE=市值/净利润TTM"
        ax.text(0.5, -0.15, source_text, transform=ax.transAxes,
                fontsize=8, ha='center', va='top', style='italic', color='gray')

        # 添加统计信息文本
        mean_val = df['PE_Mean'].iloc[0] if not df.empty else 0
        std_val = (df['PE_Upper'].iloc[0] - mean_val) if not df.empty else 0
        stats_text = f'均值:{mean_val:.1f} σ:{std_val:.1f}'
        ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                fontsize=9, verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

    def plot_revenue_cashflow(self, df: pd.DataFrame, company_name: str = "", show: bool = False) -> str:
        """绘制营收与主营业务现金流图（独立图表）"""
        fig = plt.figure(figsize=(14, 8))
        
        dates = pd.to_datetime(df['Date'])
        
        ax1 = fig.add_subplot(111)
        color1 = '#2E86AB'
        ax1.bar(dates, df['Revenue_TTM']/1e8, alpha=0.7, color=color1, label='营业总收入TTM', width=50)
        ax1.set_ylabel('营业总收入TTM(亿元)', color=color1, fontsize=12)
        ax1.tick_params(axis='y', labelcolor=color1)
        ax1.grid(True, alpha=0.3, linestyle='--')
        
        ax2 = ax1.twinx()
        color2 = '#A23B72'
        ax2.plot(dates, df['OperatingCashFlow_TTM']/1e8, color=color2,
                marker='o', linewidth=2, markersize=5, label='经营现金流TTM')
        ax2.set_ylabel('经营现金流TTM(亿元)', color=color2, fontsize=12)
        ax2.tick_params(axis='y', labelcolor=color2)
        
        main_title = f"{company_name} 营收与主营业务现金流(TTM)" if company_name else "营收与主营业务现金流(TTM)"
        ax1.set_title(main_title, fontsize=16, fontweight='bold', pad=15)
        
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=10)
        
        ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax1.xaxis.set_major_locator(mdates.YearLocator(2))
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=30, ha='right')
        
        source_text = "数据来源: main_report(营业总收入) | cash_report(经营活动现金流)"
        ax1.text(0.5, -0.12, source_text, transform=ax1.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')
        
        plt.tight_layout()
        filepath = self._save_and_show(fig, '01_revenue_cashflow.png')
        
        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass
        
        plt.close(fig)
        return filepath

    def plot_profit_cash(self, df: pd.DataFrame, company_name: str = "", show: bool = False) -> str:
        """绘制净利润与现金净增加额图（独立图表）"""
        fig = plt.figure(figsize=(14, 8))
        
        dates = pd.to_datetime(df['Date'])
        
        ax1 = fig.add_subplot(111)
        color1 = '#28A745'
        ax1.bar(dates, df['NetProfit_TTM']/1e8, alpha=0.7, color=color1, label='净利润TTM', width=50)
        ax1.set_ylabel('净利润TTM(亿元)', color=color1, fontsize=12)
        ax1.tick_params(axis='y', labelcolor=color1)
        ax1.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)
        ax1.grid(True, alpha=0.3, linestyle='--')
        
        ax2 = ax1.twinx()
        color2 = '#DC3545'
        ax2.plot(dates, df['CashNetChange_TTM']/1e8, color=color2,
                marker='s', linewidth=2, markersize=5, label='现金净额TTM')
        ax2.set_ylabel('现金净额TTM(亿元)', color=color2, fontsize=12)
        ax2.tick_params(axis='y', labelcolor=color2)
        ax2.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)
        
        main_title = f"{company_name} 净利润与现金净增加额(TTM)" if company_name else "净利润与现金净增加额(TTM)"
        ax1.set_title(main_title, fontsize=16, fontweight='bold', pad=15)
        
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=10)
        
        ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax1.xaxis.set_major_locator(mdates.YearLocator(2))
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=30, ha='right')
        
        source_text = "数据来源: main_report(净利润) | cash_report(现金净增加额)"
        ax1.text(0.5, -0.12, source_text, transform=ax1.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')
        
        plt.tight_layout()
        filepath = self._save_and_show(fig, '02_profit_cash.png')
        
        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass
        
        plt.close(fig)
        return filepath

    def plot_market_performance(self, df: pd.DataFrame, company_name: str = "", show: bool = False) -> str:
        """绘制市值与营收走势图（独立图表）"""
        fig = plt.figure(figsize=(14, 8))
        
        dates = pd.to_datetime(df['Date'])
        
        ax1 = fig.add_subplot(111)
        color1 = '#0066CC'
        ax1.fill_between(dates, df['MarketCap']/1e8, alpha=0.3, color=color1)
        ax1.plot(dates, df['MarketCap']/1e8, color=color1, linewidth=2, label='市值')
        ax1.set_ylabel('市值(亿元)', color=color1, fontsize=12)
        ax1.tick_params(axis='y', labelcolor=color1)
        ax1.grid(True, alpha=0.3, linestyle='--')
        
        ax2 = ax1.twinx()
        color2 = '#FF6600'
        ax2.plot(dates, df['Revenue_TTM']/1e8, color=color2,
                linewidth=2, label='营收TTM', linestyle='--')
        ax2.set_ylabel('营收TTM(亿元)', color=color2, fontsize=12)
        ax2.tick_params(axis='y', labelcolor=color2)
        
        main_title = f"{company_name} 市值与营收走势(TTM)" if company_name else "市值与营收走势(TTM)"
        ax1.set_title(main_title, fontsize=16, fontweight='bold', pad=15)
        
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=10)
        
        ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax1.xaxis.set_major_locator(mdates.YearLocator(1))
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=30, ha='right')
        
        source_text = "数据来源: value(市值=总股本×收盘价) | main_report(营收)"
        ax1.text(0.5, -0.12, source_text, transform=ax1.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')
        
        plt.tight_layout()
        filepath = self._save_and_show(fig, '03_market_performance.png')
        
        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass
        
        plt.close(fig)
        return filepath

    def plot_pe_analysis_single(self, df: pd.DataFrame, company_name: str = "", show: bool = False) -> str:
        """绘制市盈率分析图（独立图表）"""
        fig = plt.figure(figsize=(14, 8))
        
        dates = pd.to_datetime(df['Date'])
        ax = fig.add_subplot(111)
        
        ax.plot(dates, df['PE'], color='#2E86AB', linewidth=2, label='市盈率(PE)', alpha=0.8)
        ax.plot(dates, df['PE_Mean'], color='#28A745', linewidth=2, 
                linestyle='--', label='平均值')
        ax.plot(dates, df['PE_Upper'], color='#DC3545', linewidth=1.5, 
                linestyle=':', label='均值+1σ')
        ax.plot(dates, df['PE_Lower'], color='#DC3545', linewidth=1.5, 
                linestyle=':', label='均值-1σ')
        ax.fill_between(dates, df['PE_Lower'], df['PE_Upper'], alpha=0.1, color='gray')
        
        ax.set_ylabel('市盈率(PE)', fontsize=12)
        ax.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)
        ax.grid(True, alpha=0.3, linestyle='--')
        ax.tick_params(axis='both', labelsize=10)
        
        main_title = f"{company_name} 市盈率分析" if company_name else "市盈率分析"
        ax.set_title(main_title, fontsize=16, fontweight='bold', pad=15)
        ax.legend(loc='upper right', fontsize=10)
        
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax.xaxis.set_major_locator(mdates.YearLocator(1))
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=30, ha='right')
        
        source_text = "数据来源: value(市值) | main_report(净利润TTM) | PE=市值/净利润TTM"
        ax.text(0.5, -0.12, source_text, transform=ax.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')
        
        if not df.empty:
            mean_val = df['PE_Mean'].iloc[0] if 'PE_Mean' in df.columns else 0
            std_val = (df['PE_Upper'].iloc[0] - mean_val) if 'PE_Upper' in df.columns else 0
            stats_text = f'均值:{mean_val:.1f} σ:{std_val:.1f}'
            ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                    fontsize=10, verticalalignment='top',
                    bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
        
        plt.tight_layout()
        filepath = self._save_and_show(fig, '04_pe_analysis.png')
        
        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass
        
        plt.close(fig)
        return filepath
    
    def display_charts(self):
        """显示图表"""
        print(f"\n{'='*60}")
        print(f"已生成图表:")
        print(f"{'='*60}")
        for i, filepath in enumerate(self.generated_files, 1):
            print(f"{i}. {filepath}")
        print(f"{'='*60}\n")
        
        plt.show()
    
    def clear(self):
        """清除已生成的图表记录"""
        self.generated_files = []

    def plot_ps_analysis(self, df: pd.DataFrame, company_name: str = "", show: bool = False) -> str:
        """
        绘制市销率分析图

        :param df: 包含PS, PS_Mean, PS_Upper, PS_Lower的数据
        :param company_name: 公司名称
        :param show: 是否立即显示图表
        :return: 保存的文件路径
        """
        fig, ax = plt.subplots(figsize=(14, 8))

        dates = pd.to_datetime(df['Date'])

        ax.plot(dates, df['PS'], color='#2E86AB', linewidth=1, label='市销率(PS)', alpha=0.8)
        ax.plot(dates, df['PS_Mean'], color='#28A745', linewidth=2,
                linestyle='--', label='平均值')
        ax.plot(dates, df['PS_Upper'], color='#DC3545', linewidth=1.5,
                linestyle=':', label='均值+1σ')
        ax.plot(dates, df['PS_Lower'], color='#DC3545', linewidth=1.5,
                linestyle=':', label='均值-1σ')
        ax.fill_between(dates, df['PS_Lower'], df['PS_Upper'], alpha=0.1, color='gray')

        ax.set_ylabel('市销率(PS)', fontsize=12)
        ax.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)
        ax.grid(True, alpha=0.3, linestyle='--')

        main_title = f"{company_name} 市销率分析" if company_name else "市销率分析"
        ax.set_title(main_title, fontsize=16, fontweight='bold')
        ax.legend(loc='upper right', fontsize=10)

        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax.xaxis.set_major_locator(mdates.YearLocator(1))
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=30, ha='right')

        source_text = "数据来源: value(市值) | main_report(营收TTM) | PS=市值/营收TTM"
        ax.text(0.5, -0.12, source_text, transform=ax.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')

        if not df.empty:
            mean_val = df['PS_Mean'].iloc[0] if 'PS_Mean' in df.columns else 0
            std_val = (df['PS_Upper'].iloc[0] - mean_val) if 'PS_Upper' in df.columns else 0
            stats_text = f'均值:{mean_val:.2f} σ:{std_val:.2f}'
            ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                    fontsize=10, verticalalignment='top',
                    bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

        filepath = self._save_and_show(fig, 'ps_analysis.png')

        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass

        plt.close(fig)
        return filepath

    def plot_cost_analysis(self, df: pd.DataFrame, company_name: str = "", show: bool = False) -> str:
        """
        绘制成本分析图（营业成本和营收）

        :param df: 包含Revenue, OperatingCost的数据
        :param company_name: 公司名称
        :param show: 是否立即显示图表
        :return: 保存的文件路径
        """
        fig, ax1 = plt.subplots(figsize=(14, 8))

        dates = pd.to_datetime(df['Date'])

        color1 = '#2E86AB'
        ax1.bar(dates, df['Revenue']/1e8, alpha=0.7, color=color1, label='营业总收入', width=50)
        ax1.set_ylabel('营业总收入(亿元)', color=color1, fontsize=12)
        ax1.tick_params(axis='y', labelcolor=color1)
        ax1.grid(True, alpha=0.3, linestyle='--')

        ax2 = ax1.twinx()
        color2 = '#DC3545'
        ax2.plot(dates, df['OperatingCost']/1e8, color=color2,
                marker='s', linewidth=2, markersize=5, label='营业支出')
        ax2.set_ylabel('营业支出(亿元)', color=color2, fontsize=12)
        ax2.tick_params(axis='y', labelcolor=color2)

        main_title = f"{company_name} 成本分析" if company_name else "成本分析"
        ax1.set_title(main_title, fontsize=16, fontweight='bold')

        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=10)

        ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax1.xaxis.set_major_locator(mdates.YearLocator(1))
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=30, ha='right')

        source_text = "数据来源: benefit_report(营业总收入, 营业支出)"
        ax1.text(0.5, -0.12, source_text, transform=ax1.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')

        plt.tight_layout()
        filepath = self._save_and_show(fig, 'cost_analysis.png')

        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass

        plt.close(fig)
        return filepath

    def plot_growth_rate(self, growth_data: dict, company_name: str = "", show: bool = False) -> str:
        """
        绘制近X年平均增速图
        """
        fig, ax = plt.subplots(figsize=(14, 8))

        if 'error' in growth_data:
            ax.text(0.5, 0.5, f"数据不足: {growth_data['error']}",
                   ha='center', va='center', transform=ax.transAxes, fontsize=14)
            filepath = self._save_and_show(fig, 'growth_rate.png')
            plt.close(fig)
            return filepath

        years = growth_data['years']
        growth_rates = growth_data['growth_rates']
        cagr = growth_data.get('cagr', 0)
        avg_growth = growth_data.get('avg_growth', 0)

        colors = ['#28A745' if r >= 0 else '#DC3545' for r in growth_rates]
        bars = ax.bar(years, growth_rates, color=colors, alpha=0.7, width=0.6)

        ax.axhline(y=avg_growth, color='#2E86AB', linestyle='--', linewidth=2, label=f'平均增速: {avg_growth:.2f}%')
        ax.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)

        for bar, rate in zip(bars, growth_rates):
            height = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2., height,
                   f'{rate:.2f}%',
                   ha='center', va='bottom' if height > 0 else 'top',
                   fontsize=10, fontweight='bold')

        ax.set_xlabel('年份', fontsize=12)
        ax.set_ylabel('营收增长率(%)', fontsize=12)

        period = growth_data.get('period', '')
        main_title = f"{company_name} 营收增长率 ({period})" if company_name else f"营收增长率 ({period})"
        ax.set_title(main_title, fontsize=16, fontweight='bold')

        ax.legend(loc='upper right', fontsize=10)
        ax.grid(True, alpha=0.3, linestyle='--', axis='y')

        stats_text = f'CAGR: {cagr:.2f}%'
        ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                fontsize=11, verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

        source_text = "数据来源: main_report(营业总收入)"
        ax.text(0.5, -0.08, source_text, transform=ax.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')

        plt.tight_layout()
        filepath = self._save_and_show(fig, 'growth_rate.png')

        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass

        plt.close(fig)
        return filepath

    def plot_balance_sheet_detail(self, balance_data: dict, company_name: str = "", show: bool = False) -> str:
        """
        绘制最近一年资产负债表详情图

        :param balance_data: 包含各项资产负债数据的字典
        :param company_name: 公司名称
        :param show: 是否立即显示图表
        :return: 保存的文件路径
        """
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(18, 10))

        if 'error' in balance_data:
            ax1.text(0.5, 0.5, f"数据不足: {balance_data['error']}",
                    ha='center', va='center', transform=ax1.transAxes, fontsize=14)
            filepath = self._save_and_show(fig, 'balance_sheet_detail.png')
            plt.close(fig)
            return filepath

        assets = balance_data.get('assets', {})
        liabilities = balance_data.get('liabilities', {})
        report_date = balance_data.get('date', '')

        asset_items = list(assets.keys())
        asset_values = [v/1e8 for v in assets.values()]
        asset_colors = plt.cm.Blues(np.linspace(0.4, 0.9, len(asset_items)))

        bars1 = ax1.barh(asset_items, asset_values, color=asset_colors)
        ax1.set_xlabel('金额(亿元)', fontsize=11)
        ax1.set_title(f'资产项目 ({report_date})', fontsize=14, fontweight='bold')

        for i, (bar, val) in enumerate(zip(bars1, asset_values)):
            width = bar.get_width()
            ax1.text(width, bar.get_y() + bar.get_height()/2.,
                    f'{val:.0f}',
                    ha='left', va='center', fontsize=9)

        liability_items = list(liabilities.keys())
        liability_values = [v/1e8 for v in liabilities.values()]
        liability_colors = plt.cm.Reds(np.linspace(0.4, 0.9, len(liability_items)))

        bars2 = ax2.barh(liability_items, liability_values, color=liability_colors)
        ax2.set_xlabel('金额(亿元)', fontsize=11)
        ax2.set_title(f'负债项目 ({report_date})', fontsize=14, fontweight='bold')

        for i, (bar, val) in enumerate(zip(bars2, liability_values)):
            width = bar.get_width()
            ax2.text(width, bar.get_y() + bar.get_height()/2.,
                    f'{val:.0f}',
                    ha='left', va='center', fontsize=9)

        main_title = f"{company_name} 资产负债表详情" if company_name else "资产负债表详情"
        fig.suptitle(main_title, fontsize=16, fontweight='bold')

        plt.tight_layout()
        filepath = self._save_and_show(fig, 'balance_sheet_detail.png')

        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass

        plt.close(fig)
        return filepath

    def plot_balance_sheet_category(self, category_data: dict, company_name: str = "", show: bool = False) -> str:
        """
        绘制资产负债表分类图（4大类）

        :param category_data: 包含4大类数据的字典
        :param company_name: 公司名称
        :param show: 是否立即显示图表
        :return: 保存的文件路径
        """
        fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(16, 12))

        if 'error' in category_data:
            ax1.text(0.5, 0.5, f"数据不足: {category_data['error']}",
                    ha='center', va='center', transform=ax1.transAxes, fontsize=14)
            filepath = self._save_and_show(fig, 'balance_sheet_category.png')
            plt.close(fig)
            return filepath

        report_date = category_data.get('date', '')

        categories = [
            ('current_assets', '流动资产', ax1, 'Greens'),
            ('non_current_assets', '非流动资产', ax2, 'Blues'),
            ('current_liabilities', '流动负债', ax3, 'Oranges'),
            ('non_current_liabilities', '非流动负债', ax4, 'Reds')
        ]

        for key, title, ax, cmap_name in categories:
            data = category_data.get(key, {})
            if not data:
                ax.text(0.5, 0.5, '无数据', ha='center', va='center', transform=ax.transAxes)
                ax.set_title(title, fontsize=12, fontweight='bold')
                continue

            items = list(data.keys())
            values = [v/1e8 for v in data.values()]

            cmap = plt.get_cmap(cmap_name)
            colors = cmap(np.linspace(0.4, 0.9, len(items)))

            bars = ax.barh(items, values, color=colors)
            ax.set_xlabel('金额(亿元)', fontsize=10)
            ax.set_title(f'{title} ({report_date})', fontsize=12, fontweight='bold')

            for bar, val in zip(bars, values):
                width = bar.get_width()
                ax.text(width, bar.get_y() + bar.get_height()/2.,
                        f'{val:.0f}',
                        ha='left', va='center', fontsize=8)

        main_title = f"{company_name} 资产负债表分类" if company_name else "资产负债表分类"
        fig.suptitle(main_title, fontsize=16, fontweight='bold')

        plt.tight_layout()
        filepath = self._save_and_show(fig, 'balance_sheet_category.png')

        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass

        plt.close(fig)
        return filepath

    def plot_sales_cash_flow(self, df: pd.DataFrame, company_name: str = "", show: bool = False) -> str:
        """
        绘制销售商品收到的现金图（主业现金流）

        :param df: 包含Revenue, SalesCashFlow的数据
        :param company_name: 公司名称
        :param show: 是否立即显示图表
        :return: 保存的文件路径
        """
        fig, ax1 = plt.subplots(figsize=(14, 8))

        dates = pd.to_datetime(df['Date'])

        color1 = '#2E86AB'
        ax1.bar(dates, df['Revenue']/1e8, alpha=0.6, color=color1, label='营业总收入', width=50)
        ax1.set_ylabel('营业总收入(亿元)', color=color1, fontsize=12)
        ax1.tick_params(axis='y', labelcolor=color1)
        ax1.grid(True, alpha=0.3, linestyle='--')

        ax2 = ax1.twinx()
        color2 = '#28A745'
        if 'SalesCashFlow' in df.columns and df['SalesCashFlow'].notna().any():
            ax2.plot(dates, df['SalesCashFlow']/1e8, color=color2,
                    marker='o', linewidth=2, markersize=5, label='销售商品收到的现金')
            ax2.set_ylabel('销售商品收到的现金(亿元)', color=color2, fontsize=12)
            ax2.tick_params(axis='y', labelcolor=color2)
        elif 'OperatingCashFlow' in df.columns:
            ax2.plot(dates, df['OperatingCashFlow']/1e8, color=color2,
                    marker='o', linewidth=2, markersize=5, label='经营活动现金流')
            ax2.set_ylabel('经营活动现金流(亿元)', color=color2, fontsize=12)
            ax2.tick_params(axis='y', labelcolor=color2)

        main_title = f"{company_name} 主业现金流" if company_name else "主业现金流"
        ax1.set_title(main_title, fontsize=16, fontweight='bold')

        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=10)

        ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax1.xaxis.set_major_locator(mdates.YearLocator(1))
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=30, ha='right')

        source_text = "数据来源: main_report(营业总收入) | cash_report(经营活动现金流)"
        ax1.text(0.5, -0.12, source_text, transform=ax1.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')

        plt.tight_layout()
        filepath = self._save_and_show(fig, 'sales_cash_flow.png')

        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass

        plt.close(fig)
        return filepath

        years = growth_data['years']
        growth_rates = growth_data['growth_rates']
        cagr = growth_data.get('cagr', 0)
        avg_growth = growth_data.get('avg_growth', 0)

        colors = ['#28A745' if r >= 0 else '#DC3545' for r in growth_rates]
        bars = ax.bar(years, growth_rates, color=colors, alpha=0.7, width=0.6)

        ax.axhline(y=avg_growth, color='#2E86AB', linestyle='--', linewidth=2, label=f'平均增速: {avg_growth:.2f}%')
        ax.axhline(y=0, color='gray', linestyle='-', linewidth=0.5)

        for bar, rate in zip(bars, growth_rates):
            height = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2., height,
                   f'{rate:.2f}%',
                   ha='center', va='bottom' if height > 0 else 'top',
                   fontsize=10, fontweight='bold')

        ax.set_xlabel('年份', fontsize=12)
        ax.set_ylabel('营收增长率(%)', fontsize=12)

        period = growth_data.get('period', '')
        main_title = f"{company_name} 营收增长率 ({period})" if company_name else f"营收增长率 ({period})"
        ax.set_title(main_title, fontsize=16, fontweight='bold')

        ax.legend(loc='upper right', fontsize=10)
        ax.grid(True, alpha=0.3, linestyle='--', axis='y')

        stats_text = f'CAGR: {cagr:.2f}%'
        ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                fontsize=11, verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

        source_text = "数据来源: main_report(营业总收入)"
        ax.text(0.5, -0.08, source_text, transform=ax.transAxes,
                fontsize=9, ha='center', va='top', style='italic', color='gray')

        plt.tight_layout()
        filepath = self._save_and_show(fig, 'growth_rate.png')

        if show:
            try:
                import matplotlib
                if matplotlib.get_backend() != 'Agg':
                    plt.show()
            except:
                pass

        plt.close(fig)
        return filepath
