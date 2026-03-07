"""
金融数据加载模块
统一加载各类财务数据文件
"""
import pandas as pd
import os
from typing import Dict, Optional, Tuple


class DataLoader:
    """统一数据加载器，支持加载各种财务数据文件"""
    
    def __init__(self, company_code: str, company_name: str = "", data_dir: str = "company_data"):
        """
        初始化数据加载器
        
        :param company_code: 股票代码，如 "600900"
        :param company_name: 公司名称，如 "长江电力"
        :param data_dir: 数据根目录
        """
        self.company_code = company_code
        self.company_name = company_name
        self.data_dir = data_dir
        self.company_dir = os.path.join(data_dir, company_code)
        
        # 文件路径映射
        self.file_paths = {
            'main': os.path.join(self.company_dir, f"{company_code}_main_report.xls"),
            'benefit': os.path.join(self.company_dir, f"{company_code}_benefit_report.xls"),
            'cash': os.path.join(self.company_dir, f"{company_code}_cash_report.xls"),
            'debt': os.path.join(self.company_dir, f"{company_code}_debt_report.xls"),
            'value': os.path.join(self.company_dir, f"{company_code}_value.xls"),
        }
        
        # 缓存加载的数据
        self._cache: Dict[str, pd.DataFrame] = {}
    
    def _load_excel(self, file_key: str, **kwargs) -> Optional[pd.DataFrame]:
        """加载Excel文件并缓存"""
        if file_key in self._cache:
            return self._cache[file_key]
        
        file_path = self.file_paths.get(file_key)
        if not file_path or not os.path.exists(file_path):
            print(f"Warning: File not found: {file_path}")
            return None
        
        try:
            df = pd.read_excel(file_path, **kwargs)
            # 将第一列（通常是日期列）转换为datetime
            if not df.empty and len(df.columns) > 0:
                first_col = df.columns[0]
                df[first_col] = pd.to_datetime(df[first_col], errors='coerce')
            self._cache[file_key] = df
            return df
        except Exception as e:
            print(f"Error loading {file_path}: {e}")
            return None
    
    def load_main_report(self) -> Optional[pd.DataFrame]:
        """加载主要财务指标报表"""
        return self._load_excel('main')
    
    def load_benefit_report(self) -> Optional[pd.DataFrame]:
        """加载利润表"""
        return self._load_excel('benefit')
    
    def load_cash_report(self) -> Optional[pd.DataFrame]:
        """加载现金流量表"""
        return self._load_excel('cash')
    
    def load_debt_report(self) -> Optional[pd.DataFrame]:
        """加载资产负债表"""
        return self._load_excel('debt')
    
    def load_value_data(self) -> Optional[pd.DataFrame]:
        """加载股价和市值数据"""
        df = self._load_excel('value')
        if df is not None:
            # 确保日期列正确命名
            if '交易日期' in df.columns:
                df = df.rename(columns={'交易日期': 'Date'})
            # 计算市值
            if '总股本' in df.columns and '收盘价' in df.columns:
                # 使用前向填充处理缺失的总股本数据
                df['总股本'] = df['总股本'].ffill()
                df['MarketCap'] = df['总股本'] * df['收盘价']
            # 按日期排序
            df = df.sort_values('Date').reset_index(drop=True)
        return df
    
    def get_quarterly_data(self) -> pd.DataFrame:
        """
        获取整合的季度财务数据
        合并 main_report 和 cash_report 的关键字段
        """
        main_df = self.load_main_report()
        cash_df = self.load_cash_report()
        
        if main_df is None:
            raise ValueError("Main report data is required")
        
        # 获取日期列
        date_col = main_df.columns[0]
        
        # 从 main_report 提取关键字段
        quarterly_data = pd.DataFrame()
        quarterly_data['Date'] = main_df[date_col]
        
        # 总营收
        if '营业总收入(元)' in main_df.columns:
            quarterly_data['Revenue'] = main_df['营业总收入(元)']
        elif '一、营业总收入(元)' in main_df.columns:
            quarterly_data['Revenue'] = main_df['一、营业总收入(元)']
        
        # 净利润
        if '净利润(元)' in main_df.columns:
            quarterly_data['NetProfit'] = main_df['净利润(元)']
        
        # 从 cash_report 提取现金流数据
        if cash_df is not None:
            cash_date_col = cash_df.columns[0]
            
            # 主营业务现金流（经营活动产生的现金流量净额）
            if '经营活动产生的现金流量净额(元)' in cash_df.columns:
                quarterly_data['OperatingCashFlow'] = cash_df['经营活动产生的现金流量净额(元)'].values
            
            # 现金净额（现金及现金等价物净增加额）
            cash_net_cols = ['五、现金及现金等价物净增加额(元)', '现金及现金等价物净增加额(元)']
            for col in cash_net_cols:
                if col in cash_df.columns:
                    quarterly_data['CashNetChange'] = cash_df[col].values
                    break
        
        # 按日期排序
        quarterly_data = quarterly_data.sort_values('Date').reset_index(drop=True)
        
        return quarterly_data
    
    def get_all_data(self) -> Dict[str, pd.DataFrame]:
        """获取所有数据"""
        return {
            'main': self.load_main_report(),
            'benefit': self.load_benefit_report(),
            'cash': self.load_cash_report(),
            'debt': self.load_debt_report(),
            'value': self.load_value_data(),
            'quarterly': self.get_quarterly_data(),
        }
