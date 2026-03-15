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
    
    def calculate_ttm(self, column: str, is_cumulative: bool = False) -> pd.DataFrame:
        """
        计算滚动 TTM 数据（Trailing Twelve Months）
        
        对于单季度值（如营收、净利润）：
        公式：当年Qn_TTM = 上年12月年报 - 上年Qn + 当年Qn
        例如：2024年3月 TTM = 2023年12月 - 2023年3月 + 2024年3月
        
        对于累计值（如现金流，银行报表通常为年初到报告期的累计）：
        公式：当年Qn_TTM = 当年Qn累计 - 当年Q(n-1)累计 + 上年Q4累计
        例如：2024年3月 TTM = 2024年3月累计 + 2023年Q4累计（因为Q1没有Q0）
        例如：2024年6月 TTM = 2024年6月累计 - 2024年3月累计 + 2023年Q4累计
        
        :param column: 要计算 TTM 的列名
        :param is_cumulative: 是否为累计值（银行现金流数据通常为累计值）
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
            
            if is_cumulative:
                # 累计值TTM计算
                # 查找当年上一季度数据（如果是Q1则没有）
                current_year = current_date.year
                current_month = current_date.month
                
                # 查找上年Q4累计值
                prev_year_dec = df[
                    (df['Date'].dt.year == current_year - 1) & 
                    (df['Date'].dt.month == 12)
                ]
                
                if prev_year_dec.empty:
                    ttm_values.append(np.nan)
                    continue
                
                val_prev_dec = prev_year_dec.iloc[0][column]
                if pd.isna(val_prev_dec):
                    ttm_values.append(np.nan)
                    continue
                
                # 确定上一季度的月份
                prev_q_month = None
                if current_month == 3:  # Q1
                    # Q1 TTM = Q1累计 + 上年Q4（全年） - 0 = 全年 + Q1（不对）
                    # 实际上Q1 TTM应该是：上年Q2+Q3+Q4 + 当年Q1
                    # 但由于我们只有累计值，Q1 TTM无法准确计算，暂用Q1累计 + 上年Q4 - 上年Q1
                    prev_q_same = df[
                        (df['Date'].dt.year == current_year - 1) & 
                        (df['Date'].dt.month == 3)
                    ]
                    if not prev_q_same.empty:
                        val_prev_q = prev_q_same.iloc[0][column]
                        if pd.notna(val_prev_q):
                            ttm = current_val + val_prev_dec - val_prev_q
                            ttm_values.append(ttm)
                        else:
                            ttm_values.append(np.nan)
                    else:
                        ttm_values.append(np.nan)
                    continue
                elif current_month == 6:  # Q2
                    prev_q_month = 3
                elif current_month == 9:  # Q3
                    prev_q_month = 6
                else:
                    ttm_values.append(np.nan)
                    continue
                
                # 查找当年上一季度数据
                prev_q = df[
                    (df['Date'].dt.year == current_year) & 
                    (df['Date'].dt.month == prev_q_month)
                ]
                
                if not prev_q.empty:
                    val_prev_q = prev_q.iloc[0][column]
                    if pd.notna(val_prev_q):
                        # TTM = 当年Qn累计 - 当年Q(n-1)累计 + 上年Q4累计
                        ttm = current_val - val_prev_q + val_prev_dec
                        ttm_values.append(ttm)
                    else:
                        ttm_values.append(np.nan)
                else:
                    ttm_values.append(np.nan)
            else:
                # 单季度值TTM计算（原有逻辑）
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
        将季度数据对齐到周级（用于与股价数据合并）
        
        使用 merge_asof 进行最近邻匹配
        """
        weekly = self.value.copy()
        quarterly = quarterly_df.copy()
        
        # 确保日期列都是 datetime 类型
        weekly['Date'] = pd.to_datetime(weekly['Date'])
        quarterly['Date'] = pd.to_datetime(quarterly['Date'])
        
        # 使用 merge_asof 进行最近邻匹配（向前查找最近的季度数据）
        merged = pd.merge_asof(
            weekly.sort_values('Date'),
            quarterly.sort_values('Date'),
            on='Date',
            direction='backward'  # 向前查找最近的季度数据
        )
        
        return merged.sort_values('Date')
    
    def get_chart1_data(self) -> pd.DataFrame:
        """
        获取图表1数据：总营收TTM和主营业务现金流TTM（季度）
        """
        # 确保已经计算了 TTM
        # Revenue是单季度值，OperatingCashFlow是累计值（银行报表）
        if 'Revenue_TTM' not in self.quarterly.columns:
            self.calculate_ttm('Revenue', is_cumulative=False)
        if 'OperatingCashFlow_TTM' not in self.quarterly.columns:
            self.calculate_ttm('OperatingCashFlow', is_cumulative=True)
        
        df = self.quarterly[['Date', 'Revenue_TTM', 'OperatingCashFlow_TTM']].copy()
        return self._get_continuous_data(df, ['Revenue_TTM', 'OperatingCashFlow_TTM'])
    
    def get_chart2_data(self) -> pd.DataFrame:
        """
        获取图表2数据：净利润TTM和现金净额TTM（季度）
        """
        # 确保已经计算了 TTM
        # NetProfit是单季度值，CashNetChange是累计值（银行报表）
        if 'NetProfit_TTM' not in self.quarterly.columns:
            self.calculate_ttm('NetProfit', is_cumulative=False)
        if 'CashNetChange_TTM' not in self.quarterly.columns:
            self.calculate_ttm('CashNetChange', is_cumulative=True)

        df = self.quarterly[['Date', 'NetProfit_TTM', 'CashNetChange_TTM']].copy()
        return self._get_continuous_data(df, ['NetProfit_TTM', 'CashNetChange_TTM'])
    
    def get_chart3_data(self) -> pd.DataFrame:
        """
        获取图表3数据：市值和营收TTM（周级）
        """
        # 确保已经计算了营收TTM
        if 'Revenue_TTM' not in self.quarterly.columns:
            self.calculate_ttm('Revenue')
        
        # 将季度数据对齐到周级
        df = self.align_quarterly_to_weekly(self.quarterly[['Date', 'Revenue_TTM']])
        
        # 合并市值数据
        df = df[['Date', 'MarketCap', 'Revenue_TTM']].copy()
        return self._get_continuous_data(df, ['MarketCap', 'Revenue_TTM'])
    
    def get_chart4_data(self) -> pd.DataFrame:
        """
        获取图表4数据：市盈率及统计线（周级）
        """
        df = self.calculate_pe_ratio('NetProfit_TTM')
        
        stats = self.calculate_pe_statistics(df['PE'])
        
        df['PE_Mean'] = stats['mean']
        df['PE_Upper'] = stats['upper']
        df['PE_Lower'] = stats['lower']
        
        return df
    
    def get_chart5_data(self) -> pd.DataFrame:
        """
        获取图表5数据：市销率及统计线（周级）
        """
        df = self.calculate_ps_ratio('Revenue_TTM')
        
        stats = self.calculate_ps_statistics(df['PS'])
        
        df['PS_Mean'] = stats['mean']
        df['PS_Upper'] = stats['upper']
        df['PS_Lower'] = stats['lower']
        
        return df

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
    
    def calculate_ps_ratio(self, revenue_col: str = 'Revenue_TTM') -> pd.DataFrame:
        """
        计算市销率 (PS Ratio)
        
        PS = 市值 / 营收TTM
        
        :param revenue_col: 营收 TTM 列名
        :return: 添加了 PS 列的 DataFrame
        """
        df = self.align_quarterly_to_weekly(self.quarterly)
        
        # 计算 PS
        if revenue_col in df.columns and 'MarketCap' in df.columns:
            # PS = 市值 / 营收TTM
            # 营收需要转换为与市值相同的单位（元）
            df['PS'] = df['MarketCap'] / df[revenue_col]
            
            # 过滤异常值（PS < 0 或 PS > 100 通常不太合理）
            df.loc[(df['PS'] < 0) | (df['PS'] > 100), 'PS'] = np.nan
        
        return df
    
    def calculate_ps_statistics(self, ps_series: pd.Series) -> Dict[str, float]:
        """
        计算市销率的统计指标
        
        :param ps_series: PS 数据序列
        :return: 包含 mean, std, upper, lower 的字典
        """
        valid_ps = ps_series.dropna()
        
        if len(valid_ps) == 0:
            return {'mean': np.nan, 'std': np.nan, 'upper': np.nan, 'lower': np.nan}
        
        mean_val = valid_ps.mean()
        std_val = valid_ps.std()
        
        return {
            'mean': mean_val,
            'std': std_val,
            'upper': mean_val + std_val,
            'lower': mean_val - std_val,
        }
    
    def calculate_growth_rate(self, years: int = 5) -> Dict[str, any]:
        """
        计算近X年的平均增速
        
        :param years: 年数，默认5年
        :return: 包含增速数据的字典
        """
        df = self.quarterly.copy()
        
        # 获取最新的年报数据（12月）
        annual_data = df[df['Date'].dt.month == 12].copy()
        annual_data = annual_data.sort_values('Date', ascending=False)
        
        if len(annual_data) < 2:
            return {'error': 'Insufficient annual data'}
        
        # 获取最近X年的数据
        recent_data = annual_data.head(years + 1)
        
        if len(recent_data) < 2:
            return {'error': 'Insufficient data for growth calculation'}
        
        # 计算各年的增速
        growth_rates = []
        revenues = []
        years_list = []
        
        for i in range(len(recent_data) - 1):
            current_revenue = recent_data.iloc[i]['Revenue']
            prev_revenue = recent_data.iloc[i + 1]['Revenue']
            year = recent_data.iloc[i]['Date'].year
            
            if pd.notna(current_revenue) and pd.notna(prev_revenue) and prev_revenue > 0:
                growth_rate = (current_revenue - prev_revenue) / prev_revenue * 100
                growth_rates.append(growth_rate)
                revenues.append(current_revenue)
                years_list.append(year)
        
        if len(growth_rates) == 0:
            return {'error': 'Cannot calculate growth rates'}
        
        # 计算平均增速（复合年化增长率 CAGR）
        start_revenue = recent_data.iloc[-1]['Revenue']
        end_revenue = recent_data.iloc[0]['Revenue']
        n_years = len(growth_rates)
        
        if pd.notna(start_revenue) and pd.notna(end_revenue) and start_revenue > 0 and n_years > 0:
            cagr = ((end_revenue / start_revenue) ** (1 / n_years) - 1) * 100
        else:
            cagr = np.nan
        
        # 简单平均增速
        avg_growth = np.mean(growth_rates)
        
        return {
            'years': years_list,
            'revenues': revenues,
            'growth_rates': growth_rates,
            'cagr': cagr,
            'avg_growth': avg_growth,
            'period': f'{recent_data.iloc[-1]["Date"].year}-{recent_data.iloc[0]["Date"].year}'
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
            if all(pd.notna(row[col]) for col in columns):
                last_valid_idx = idx
            else:
                break

        if last_valid_idx is None:
            return df.iloc[0:0]  # 返回空DataFrame

        # 返回从开头到last_valid_idx的所有数据
        return df.iloc[:last_valid_idx + 1].reset_index(drop=True)

    def get_chart6_data(self, benefit_df: pd.DataFrame) -> pd.DataFrame:
        """
        获取图表6数据：成本分析（营业成本和营收TTM）
        从利润表获取营业成本数据，计算TTM后与营收TTM对比
        """
        # 使用quarterly数据作为基础
        df = self.quarterly.copy()

        # 确保有Revenue_TTM
        if 'Revenue_TTM' not in df.columns:
            df = self.calculate_ttm('Revenue')

        operating_cost_data = None

        # 从benefit_df获取营业成本数据
        if benefit_df is not None and not benefit_df.empty:
            benefit_copy = benefit_df.copy()

            # 检查是否是横向格式（第一列是指标名）
            first_cell = benefit_copy.iloc[0, 0]
            is_horizontal = isinstance(first_cell, str) and ('科目' in first_cell or '指标' in first_cell)

            if is_horizontal:
                # 横向格式：行是指标，列是日期
                # 提取日期（第一行的第2列开始）
                dates = []
                for col in benefit_copy.columns[1:]:
                    try:
                        date_val = pd.to_datetime(benefit_copy.iloc[0][col])
                        dates.append(date_val)
                    except:
                        continue

                # 查找营业支出/营业成本行
                cost_values = None
                for idx, row in benefit_copy.iterrows():
                    if idx == 0:
                        continue  # 跳过日期行
                    indicator = str(row.iloc[0])
                    # 匹配营业支出/营业成本（排除子项和同比列）
                    if ('营业支出' in indicator or '营业总成本' in indicator or '营业成本' in indicator) and \
                       '同比' not in indicator and '其中' not in indicator and '利息' not in indicator:
                        cost_values = row.iloc[1:].values[:len(dates)]
                        break

                if cost_values is not None and len(dates) > 0:
                    operating_cost_data = pd.DataFrame({
                        'Date': dates,
                        'OperatingCost': pd.to_numeric(cost_values, errors='coerce')
                    })
            else:
                # 竖向格式：第一列是日期
                date_col = benefit_copy.columns[0]
                benefit_copy[date_col] = pd.to_datetime(benefit_copy[date_col], errors='coerce')

                # 查找营业成本列
                for col in benefit_copy.columns:
                    col_str = str(col)
                    if ('营业支出' in col_str or '营业总成本' in col_str or '营业成本' in col_str) and \
                       '同比' not in col_str and '其中' not in col_str:
                        operating_cost_data = benefit_copy[[date_col, col]].copy()
                        operating_cost_data.columns = ['Date', 'OperatingCost']
                        operating_cost_data['OperatingCost'] = pd.to_numeric(operating_cost_data['OperatingCost'], errors='coerce')
                        break

        # 合并营业成本数据
        if operating_cost_data is not None and not operating_cost_data.empty:
            df = df.merge(operating_cost_data, on='Date', how='left')
            
            # 将OperatingCost添加到self.quarterly以便计算TTM
            self.quarterly = self.quarterly.merge(operating_cost_data, on='Date', how='left')

            # 计算营业成本的TTM
            if 'OperatingCost_TTM' not in df.columns:
                df_with_cost_ttm = self.calculate_ttm('OperatingCost')
                df['OperatingCost_TTM'] = df_with_cost_ttm['OperatingCost_TTM']

        # 检查是否有营业成本TTM数据
        if 'OperatingCost_TTM' not in df.columns:
            return pd.DataFrame()

        # 返回包含TTM数据的结果
        result = df[['Date', 'Revenue_TTM', 'OperatingCost_TTM']].copy()
        result.columns = ['Date', 'Revenue', 'OperatingCost']
        result = result.dropna(subset=['Revenue', 'OperatingCost'])
        result = result.sort_values('Date').reset_index(drop=True)

        return result

    def get_chart7_data(self) -> pd.DataFrame:
        """
        获取图表7数据：营收TTM与主营业务现金流TTM
        """
        df = self.quarterly.copy()

        # 确保有必要的TTM列
        # Revenue是单季度值，OperatingCashFlow是累计值（银行报表）
        if 'Revenue_TTM' not in df.columns:
            df = self.calculate_ttm('Revenue', is_cumulative=False)
        if 'OperatingCashFlow_TTM' not in df.columns:
            df = self.calculate_ttm('OperatingCashFlow', is_cumulative=True)

        # 返回TTM数据
        result = df[['Date', 'Revenue_TTM', 'OperatingCashFlow_TTM']].copy()
        result.columns = ['Date', 'Revenue', 'OperatingCashFlow']
        result = result.dropna(subset=['Revenue', 'OperatingCashFlow'])
        result = result.sort_values('Date').reset_index(drop=True)

        return result
