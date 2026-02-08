import pandas as pd

class DataProcessor:
    def __init__(self, input_file):
        """
        :param input_file: 提取模块生成的Excel文件
        """
        self.df = pd.read_excel(input_file)
        # 强制转换第一列为日期类型
        self.time_col = self.df.columns[0]
        self.df[self.time_col] = pd.to_datetime(self.df[self.time_col])

    def filter_by_weekday(self, weekdays=None):
        """
        根据星期提取数据
        :param weekdays: 列表，0=周一, 6=周日。例如 [0, 4] 提取周一和周五
        """
        if weekdays is None:
            return self.df
        
        filtered_df = self.df[self.df[self.time_col].dt.weekday.isin(weekdays)].copy()
        return filtered_df

    def calculate_rolling_ttm(self, target_column):
        """
        计算滚动数据 (TTM)
        逻辑：2024.06 TTM = 2023.12 (上年年报) - 2023.06 (上年同期) + 2024.06 (本期)
        注意：这需要数据集中包含这些特定的时间点。
        """
        df = self.df.copy()
        df = df.sort_values(by=self.time_col)
        
        # 创建一个用于存储结果的列表
        ttm_values = []
        
        for idx, row in df.iterrows():
            current_date = row[self.time_col]
            current_val = row[target_column]
            
            # 如果是年底数据（假设12月），TTM通常就是它本身（或者保持原样）
            if current_date.month == 12:
                ttm_values.append(current_val)
                continue
            
            # 寻找 上一年年底 (Prev Year Dec)
            prev_year_dec_date = pd.Timestamp(year=current_date.year - 1, month=12, day=31)
            # 寻找 上一年同期 (Prev Year Same Period)
            prev_year_same_date = pd.Timestamp(year=current_date.year - 1, month=current_date.month, day=current_date.day)
            
            # 在DataFrame中查找这些值
            # 实际数据中日期可能不精确是31号或30号，这里用近似匹配或需数据清洗严格
            # 这里演示使用精确匹配，实际工程建议将日期normalize到月底
            
            # 为了容错，查找月份和年份匹配的行
            row_prev_dec = df[
                (df[self.time_col].dt.year == prev_year_dec_date.year) & 
                (df[self.time_col].dt.month == 12)
            ]
            
            row_prev_same = df[
                (df[self.time_col].dt.year == prev_year_same_date.year) & 
                (df[self.time_col].dt.month == prev_year_same_date.month)
            ]
            
            if not row_prev_dec.empty and not row_prev_same.empty:
                val_prev_dec = row_prev_dec.iloc[0][target_column]
                val_prev_same = row_prev_same.iloc[0][target_column]
                
                # 公式: 2023.12 - 2023.06 + 2024.06
                ttm = val_prev_dec - val_prev_same + current_val
                ttm_values.append(ttm)
            else:
                ttm_values.append(None) # 数据不足无法计算
                
        df[f'{target_column}_TTM'] = ttm_values
        return df