"""
金融分析器模块

提供财务数据加载、处理和可视化功能
"""

from .data_loader import DataLoader
from .data_processor import DataProcessor
from .chart_generator import ChartGenerator
from .analyzer import FinancialAnalyzer

# 保留向后兼容
from .extractor import DataExtractor
from .processor import DataProcessor as LegacyDataProcessor
from .visualizer import ChartGenerator as LegacyChartGenerator

__all__ = ['DataLoader', 'DataProcessor', 'ChartGenerator', 'FinancialAnalyzer',
           'DataExtractor', 'LegacyDataProcessor', 'LegacyChartGenerator']
