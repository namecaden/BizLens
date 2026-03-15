"""
金融数据加载模块
统一加载各类财务数据文件
支持竖向和横向两种数据格式自动适配
"""
import pandas as pd
import numpy as np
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
        
        # 缓存加载的数据
        self._cache: Dict[str, pd.DataFrame] = {}
        
        # 文件路径映射 - 支持 .xls 和 .xlsx 两种格式
        self.file_paths = self._find_files()
    
    def _find_files(self) -> Dict[str, str]:
        """查找数据文件，优先使用 .xlsx 格式，回退到 .xls"""
        files = {}
        extensions = ['.xlsx', '.xls']
        
        file_keys = {
            'main': f"{self.company_code}_main_report",
            'benefit': f"{self.company_code}_benefit_report",
            'cash': f"{self.company_code}_cash_report",
            'debt': f"{self.company_code}_debt_report",
            'value': f"{self.company_code}_value",
        }
        
        for key, base_name in file_keys.items():
            file_path = None
            for ext in extensions:
                path = os.path.join(self.company_dir, base_name + ext)
                if os.path.exists(path):
                    file_path = path
                    break
            files[key] = file_path
        
        return files
    
    def _is_vertical_format(self, df: pd.DataFrame) -> bool:
        """
        检测数据格式是否为竖向格式
        
        竖向格式：第一列是日期（实际的日期值），其他列是不同指标
        横向格式：第一列是指标名称，其他列是不同时间点的值
        
        关键区别：
        - 竖向格式：列名通常是'科目\\时间'、'日期'等，第一列的值是日期
        - 横向格式：使用header=None读取时，列名是数字0,1,2...，第一行第一列是'科目\\时间'
        """
        if df is None or df.empty:
            return False
        
        import numpy as np
        first_col = df.columns[0]
        
        # 情况1：列名是字符串（使用默认header读取）
        if isinstance(first_col, str):
            # 如果列名包含"时间"或"日期"，说明是竖向格式（第一列是日期）
            if '时间' in first_col or '日期' in first_col:
                return True
            # 如果列名包含"科目"或"指标"，进一步检查
            if '科目' in first_col or '指标' in first_col:
                # 检查第一列的值：如果是日期，则是竖向格式；如果是指标名，则是横向格式
                first_val = df[first_col].iloc[0]
                if isinstance(first_val, str) and ('科目' in first_val or '指标' in first_val):
                    return False  # 横向格式
                return True  # 竖向格式
            return True  # 默认竖向格式
        
        # 情况2：列名是数字（使用header=None读取时）
        if isinstance(first_col, (int, np.integer)):
            first_val = df.iloc[0, 0]
            if isinstance(first_val, str):
                # 如果第一行第一列包含"科目"或"指标"，说明是横向格式的财务报表
                if '科目' in first_val or '指标' in first_val:
                    return False  # 横向格式
                # 如果包含"时间"，说明是竖向格式
                if '时间' in first_val:
                    return True  # 竖向格式
        
        # 检查第一列的值：如果大部分是日期，则是竖向格式
        try:
            first_col_values = df[first_col].dropna().head(10)
            if len(first_col_values) > 0:
                # 尝试转换为日期
                parsed = pd.to_datetime(first_col_values, errors='coerce')
                # 如果超过50%能转换为日期，说明是竖向格式（日期列）
                if parsed.notna().sum() / len(first_col_values) > 0.5:
                    return True
        except:
            pass
        
        # 默认当作横向格式处理（财务报表常见格式）
        return False
    
    def _convert_horizontal_to_vertical(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        将横向格式转换为竖向格式
        
        横向格式：每行是一个数据点，列是不同字段
        竖向格式：第一列是日期，其他列是不同指标
        
        注意：对于财务报表格式（第一列是指标名），不进行转换
        """
        if df is None or df.empty:
            return df
        
        # 检查是否是财务报表格式（第一列包含"科目"或"指标"）
        import numpy as np
        first_col = df.columns[0]
        if isinstance(first_col, (int, np.integer)):
            first_val = df.iloc[0, 0]
            if isinstance(first_val, str) and ('科目' in first_val or '指标' in first_val):
                # 财务报表格式，不进行转换
                return df
        
        # 找到日期列
        date_col = None
        for col in df.columns:
            if isinstance(col, str) and ('日期' in col or '时间' in col):
                date_col = col
                break
        
        if date_col is None:
            # 假设第一列是日期
            date_col = df.columns[0]
        
        # 转换日期列
        df[date_col] = pd.to_datetime(df[date_col], errors='coerce')
        
        # 按日期排序
        df = df.sort_values(date_col).reset_index(drop=True)
        
        return df
    
    def _load_excel(self, file_key: str, **kwargs) -> Optional[pd.DataFrame]:
        """加载Excel文件并缓存，自动适配竖向/横向格式"""
        if file_key in self._cache:
            return self._cache[file_key]
        
        file_path = self.file_paths.get(file_key)
        if not file_path or not os.path.exists(file_path):
            print(f"Warning: File not found: {file_path}")
            return None
        
        try:
            # 首先尝试无header读取以检测是否有空行
            df_test = pd.read_excel(file_path, header=None, nrows=5)
            skip_rows = 0
            for i, row in df_test.iterrows():
                if row.isna().all():
                    skip_rows += 1
                else:
                    break
            
            # 根据检测结果读取文件
            if skip_rows > 0:
                df = pd.read_excel(file_path, header=None, skiprows=skip_rows)
            else:
                df = pd.read_excel(file_path, **kwargs)
            
            # 检测格式
            is_vertical = self._is_vertical_format(df)
            
            # 自动检测并转换横向格式为竖向格式
            if not is_vertical:
                print(f"  检测到横向格式，正在转换: {file_key}")
                df = self._convert_horizontal_to_vertical(df)
            
            # 将第一列（日期列）转换为datetime（只对竖向格式）
            if is_vertical and not df.empty and len(df.columns) > 0:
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
            # 处理不同的列名格式
            # 格式1 (600900): 交易日期、开盘价、最高价、最低价、收盘价、成交数量(股)、成交金额(元)、总股本
            # 格式2 (600036): 证券代码、证券简称、开始日期、截止日期、上周收盘、本周开盘、最低成交、最高成交、成交数量(股)、成交金额(元)、总股本
            
            # 日期列映射
            if '交易日期' in df.columns:
                df = df.rename(columns={'交易日期': 'Date'})
            elif '开始日期' in df.columns:
                df = df.rename(columns={'开始日期': 'Date'})
            
            # 将Date列转换为datetime（处理混合类型）
            if 'Date' in df.columns:
                df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
                # 删除无法解析的日期行
                df = df.dropna(subset=['Date'])
            
            # 价格列映射 - 统一为"收盘价"
            if '收盘价' in df.columns:
                close_col = '收盘价'
            elif '上周收盘' in df.columns:
                df = df.rename(columns={'上周收盘': '收盘价'})
                close_col = '收盘价'
            else:
                close_col = None
            
            # 计算市值
            if '总股本' in df.columns and close_col:
                # 使用前向填充处理缺失的总股本数据
                df['总股本'] = df['总股本'].ffill()
                df['MarketCap'] = df['总股本'] * df[close_col]
            
            # 按日期排序
            if 'Date' in df.columns and not df.empty:
                df = df.sort_values('Date').reset_index(drop=True)
        return df
    
    def get_quarterly_data(self) -> pd.DataFrame:
        """
        获取整合的季度财务数据
        合并 main_report 和 cash_report 的关键字段
        支持竖向和横向两种数据格式
        """
        main_df = self.load_main_report()
        cash_df = self.load_cash_report()
        
        if main_df is None:
            raise ValueError("Main report data is required")
        
        # 检测数据格式
        # 使用统一的格式检测方法
        is_vertical = self._is_vertical_format(main_df)
        is_horizontal = not is_vertical
        
        quarterly_data = pd.DataFrame()
        
        if is_horizontal:
            # 横向格式处理
            # 第一列是指标名称，第一行是日期
            date_col = main_df.columns[0]
            
            # 提取日期行（跳过第一列的"科目\\时间"）
            dates = []
            for col in main_df.columns[1:]:
                val = main_df.iloc[0][col]
                try:
                    dates.append(pd.to_datetime(val))
                except:
                    dates.append(None)
            
            quarterly_data['Date'] = dates
            
            # 从第一列查找指标名称并提取数据（跳过第一行，那是日期行）
            for idx, row in main_df.iterrows():
                if idx == 0:
                    continue  # 跳过日期行
                indicator = row.iloc[0]
                if pd.isna(indicator):
                    continue
                
                # 总营收
                if '营业总收入' in str(indicator) and '同比' not in str(indicator):
                    quarterly_data['Revenue'] = row.iloc[1:].values
                
                # 净利润
                if indicator == '净利润(元)':
                    quarterly_data['NetProfit'] = row.iloc[1:].values
        else:
            # 竖向格式处理（原有逻辑）
            date_col = main_df.columns[0]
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
            # 使用相同的逻辑检测cash格式
            cash_first_col = cash_df.columns[0]
            cash_is_horizontal = False
            
            if isinstance(cash_first_col, str):
                # 如果列名包含"时间"或"日期"，说明是竖向格式
                if '时间' in cash_first_col or '日期' in cash_first_col:
                    cash_is_horizontal = False
                # 如果列名包含"科目"或"指标"，进一步检查第一行的值
                elif '科目' in cash_first_col or '指标' in cash_first_col:
                    first_val = cash_df[cash_first_col].iloc[0]
                    if isinstance(first_val, str) and ('科目' in first_val or '指标' in first_val):
                        cash_is_horizontal = True  # 横向格式
                    else:
                        cash_is_horizontal = False  # 竖向格式
                else:
                    cash_is_horizontal = False  # 默认竖向格式
            elif isinstance(cash_first_col, (int, np.integer)):
                first_val = cash_df.iloc[0, 0]
                if isinstance(first_val, str) and ('科目' in first_val or '指标' in first_val):
                    cash_is_horizontal = True
            
            if cash_is_horizontal:
                # 横向格式：从第一列查找指标
                for idx, row in cash_df.iterrows():
                    indicator = row.iloc[0]
                    if pd.isna(indicator):
                        continue
                    
                    # 经营活动现金流
                    if '经营活动产生的现金流量净额' in str(indicator):
                        quarterly_data['OperatingCashFlow'] = row.iloc[1:].values
                    
                    # 现金净增加额
                    if '现金及现金等价物净增加额' in str(indicator):
                        quarterly_data['CashNetChange'] = row.iloc[1:].values
            else:
                # 竖向格式：按日期合并cash数据
                # cash_df可能比main_df有更多的历史数据，需要按日期对齐
                cash_date_col = cash_df.columns[0]
                
                # 创建cash数据的日期映射
                cash_data = pd.DataFrame()
                cash_data['Date'] = pd.to_datetime(cash_df[cash_date_col], errors='coerce')
                
                if '经营活动产生的现金流量净额(元)' in cash_df.columns:
                    cash_data['OperatingCashFlow'] = cash_df['经营活动产生的现金流量净额(元)'].values
                
                cash_net_cols = ['五、现金及现金等价物净增加额(元)', '现金及现金等价物净增加额(元)']
                for col in cash_net_cols:
                    if col in cash_df.columns:
                        cash_data['CashNetChange'] = cash_df[col].values
                        break
                
                # 按日期合并到quarterly_data
                quarterly_data = quarterly_data.merge(cash_data, on='Date', how='left')
        
        # 按日期排序
        quarterly_data = quarterly_data.sort_values('Date').reset_index(drop=True)
        
        # 清理数值数据：将"--"等字符串转换为NaN，并将列转换为数值类型
        numeric_cols = ['Revenue', 'NetProfit', 'OperatingCashFlow', 'CashNetChange']
        for col in numeric_cols:
            if col in quarterly_data.columns:
                # 替换常见的缺失值标记
                quarterly_data[col] = quarterly_data[col].replace(['--', '-', '', 'NaN', 'None'], pd.NA)
                # 转换为数值类型
                quarterly_data[col] = pd.to_numeric(quarterly_data[col], errors='coerce')
        
        # 对现金流数据进行前向填充（某些数据源只有年报数据，需要填充到各季度）
        cash_flow_cols = ['OperatingCashFlow', 'CashNetChange']
        for col in cash_flow_cols:
            if col in quarterly_data.columns:
                # 按年份分组，对缺失值进行前向填充
                # 这样可以确保每个季度的TTM计算都有值
                quarterly_data[col] = quarterly_data[col].ffill()
        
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
