"""
金融数据处理模块
实现 TTM 计算、数据对齐等功能
"""
import pandas as pd
import numpy as np
from typing import Optional, List, Dict
from datetime import datetime


class DataProcessor:
    """金融数据处理器，支持 TTM 计算和数据对齐"""
    
    def __init__(self, quarterly_data: pd.DataFrame, value_data: pd.DataFrame):
        """
        初始化处理器
        
        :param quarterly_data: 季度财务数据（来自 DataLoader.get_quarterly_data）
        :param value_data: 股价数据（来自 DataLoader.load_value_data）
        """
        self.quarterly = quarterly_data.copy()
        self.value = value_data.copy()
        
        # 确保日期列为 datetime 类型
        self.quarterly['Date'] = pd.to_datetime(self.quarterly['Date'])
        self.value['Date'] = pd.to_datetime(self.value['Date'])
        
        # 排序
        self.quarterly = self.quarterly.sort_values('Date').reset_index(drop=True)
        self.value = self.value.sort_values('Date').reset_index(drop=True)
    
    def calculate_ttm(self, column: str) -> pd.DataFrame:
        """
        计算滚动 TTM 数据（Trailing Twelve Months）
        
        公式：当年Qn_TTM = 上年12月年报 - 上年Qn + 当年Qn
        例如：2024年3月 TTM = 2023年12月 - 2023年3月 + 2024年3月
        
        :param column: 要计算 TTM 的列名
        :return: 添加了 {column}_TTM 列的 DataFrame
        """
        df = self.quarterly.copy()
        ttm_values = []
        
        for idx, row in df.iterrows():
            current_date = row['Date']
            current_val = row[column]
            
            if pd.isna(current_val):
                ttm_values.append(np.nan)
                continue
            
            # 如果是年底数据（12月），TTM = 当年年报数据
            if current_date.month == 12:
                ttm_values.append(current_val)
                continue
            
            # 查找上一年12月数据
            prev_year_dec = df[
                (df['Date'].dt.year == current_date.year - 1) & 
                (df['Date'].dt.month == 12)
            ]
            
            # 查找上一年同期数据
            prev_year_same = df[
                (df['Date'].dt.year == current_date.year - 1) & 
                (df['Date'].dt.month == current_date.month)
            ]
            
            if not prev_year_dec.empty and not prev_year_same.empty:
                val_prev_dec = prev_year_dec.iloc[0][column]
                val_prev_same = prev_year_same.iloc[0][column]
                
                if pd.notna(val_prev_dec) and pd.notna(val_prev_same):
                    # TTM = 上年12月 - 上年同期 + 本期
                    ttm = val_prev_dec - val_prev_same + current_val
                    ttm_values.append(ttm)
                else:
                    ttm_values.append(np.nan)
            else:
                ttm_values.append(np.nan)
        
        self.quarterly[f'{column}_TTM'] = ttm_values
        return self.quarterly
    
    def calculate_all_ttm(self) -> pd.DataFrame:
        """为所有数值列计算 TTM"""
        df = self.quarterly.copy()
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        
        for col in numeric_cols:
            if col != 'Date':
                df_with_ttm = self.calculate_ttm(col)
                df[f'{col}_TTM'] = df_with_ttm[f'{col}_TTM']
        
        self.quarterly = df
        return df
    
    def align_quarterly_to_weekly(self, quarterly_df: pd.DataFrame) -> pd.DataFrame:
        """
        将季度数据对齐到周级别数据
        
        对于每周数据，使用该日期最新的季度财务数据
        
        :param quarterly_df: 包含 TTM 的季度数据
        :return: 合并后的周级数据
        """
        value_df = self.value.copy()
        
        # 为每个股价日期找到对应的最新季度数据
        result_rows = []
        
        for _, value_row in value_df.iterrows():
            date = value_row['Date']
            
            # 找到该日期之前的最新季度数据
            mask = quarterly_df['Date'] <= date
            if mask.any():
                latest_quarter = quarterly_df[mask].iloc[-1]
                
                row = {
                    'Date': date,
                    'Close': value_row['收盘价'],
                    'MarketCap': value_row['MarketCap'],
                }
                
                # 添加所有季度数据字段
                for col in quarterly_df.columns:
                    if col != 'Date':
                        row[col] = latest_quarter[col]
                
                result_rows.append(row)
        
        result_df = pd.DataFrame(result_rows)
        return result_df
    
    def calculate_pe_ratio(self, net_profit_col: str = 'NetProfit_TTM') -> pd.DataFrame:
        """
        计算市盈率 (PE Ratio)
        
        PE = 市值 / 净利润TTM
        
        :param net_profit_col: 净利润 TTM 列名
        :return: 添加了 PE 列的 DataFrame
        """
        df = self.align_quarterly_to_weekly(self.quarterly)
        
        # 计算 PE
        if net_profit_col in df.columns and 'MarketCap' in df.columns:
            # PE = 市值 / 净利润TTM
            # 净利润需要转换为与市值相同的单位（元）
            df['PE'] = df['MarketCap'] / df[net_profit_col]
            
            # 过滤异常值（PE < 0 或 PE > 100 通常不太合理）
            df.loc[(df['PE'] < 0) | (df['PE'] > 100), 'PE'] = np.nan
        
        return df
    
    def calculate_pe_statistics(self, pe_series: pd.Series) -> Dict[str, float]:
        """
        计算市盈率的统计指标
        
        :param pe_series: PE 数据序列
        :return: 包含 mean, std, upper, lower 的字典
        """
        valid_pe = pe_series.dropna()
        
        if len(valid_pe) == 0:
            return {'mean': np.nan, 'std': np.nan, 'upper': np.nan, 'lower': np.nan}
        
        mean_val = valid_pe.mean()
        std_val = valid_pe.std()
        
        return {
            'mean': mean_val,
            'std': std_val,
            'upper': mean_val + std_val,
            'lower': mean_val - std_val,
        }
    
    def _get_continuous_data(self, df: pd.DataFrame, columns: list) -> pd.DataFrame:
        """
        获取从最新连续数据开始的数据段
        从后往前查找，直到遇到空值为止
        """
        df = df.copy()

        # 从最后一行开始向前查找连续非空数据
        last_valid_idx = None
        for idx in range(len(df) - 1, -1, -1):
            row = df.iloc[idx]
            # 检查所有指定列是否都有值
            all_valid = all(pd.notna(row.get(col)) for col in columns if col in df.columns)
            if all_valid:
                last_valid_idx = idx
            else:
                # 遇到空值，停止查找
                if last_valid_idx is not None:
                    break

        if last_valid_idx is not None:
            # 返回从第一个有效数据到最新的连续数据
            return df.iloc[last_valid_idx:].reset_index(drop=True)
        else:
            # 如果没有找到有效数据，返回空DataFrame
            return df.iloc[0:0]

    def get_chart1_data(self) -> pd.DataFrame:
        """
        获取图表1数据：总营收TTM和主营业务现金流TTM（季度）
        从最新连续数据处开始
        """
        # 确保已经计算了 TTM
        for col in ['Revenue', 'OperatingCashFlow']:
            if f'{col}_TTM' not in self.quarterly.columns:
                self.calculate_ttm(col)

        df = self.quarterly[['Date', 'Revenue_TTM', 'OperatingCashFlow_TTM']].copy()
        return self._get_continuous_data(df, ['Revenue_TTM', 'OperatingCashFlow_TTM'])

    def get_chart2_data(self) -> pd.DataFrame:
        """
        获取图表2数据：净利润TTM和现金净额TTM（季度）
        从最新连续数据处开始
        """
        # 确保已经计算了 TTM
        for col in ['NetProfit', 'CashNetChange']:
            if f'{col}_TTM' not in self.quarterly.columns:
                self.calculate_ttm(col)

        df = self.quarterly[['Date', 'NetProfit_TTM', 'CashNetChange_TTM']].copy()
        return self._get_continuous_data(df, ['NetProfit_TTM', 'CashNetChange_TTM'])

    def get_chart3_data(self) -> pd.DataFrame:
        """
        获取图表3数据：市值和营收TTM（周级）
        从最新连续数据处开始
        """
        # 确保已经计算了 TTM
        if 'Revenue_TTM' not in self.quarterly.columns:
            self.calculate_ttm('Revenue')

        df = self.align_quarterly_to_weekly(self.quarterly)
        df = df[['Date', 'MarketCap', 'Revenue_TTM']].copy()
        return self._get_continuous_data(df, ['MarketCap', 'Revenue_TTM'])
    
    def get_chart4_data(self) -> pd.DataFrame:
        """
        获取图表4数据：市盈率及统计线（周级）
        """
        df = self.calculate_pe_ratio('NetProfit_TTM')
        
        # 计算统计指标
        stats = self.calculate_pe_statistics(df['PE'])
        
        # 添加统计线
        df['PE_Mean'] = stats['mean']
        df['PE_Upper'] = stats['upper']
        df['PE_Lower'] = stats['lower']
        
        return df
