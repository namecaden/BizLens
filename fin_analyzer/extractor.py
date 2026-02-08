import pandas as pd
import os

class DataExtractor:
    def __init__(self):
        pass

    def extract_data(self, file_list, orientation='vertical', keywords=None, output_file='extracted_data.xlsx', time_col_name='Date'):
        """
        :param file_list: 输入的Excel文件路径列表
        :param orientation: 'vertical' (项目在A列, 值在B列) 或 'horizontal' (项目在第一行, 值在下面)
        :param keywords: 需要提取的字段列表 (如 ['营业收入', '净利润'])
        :param output_file: 输出文件名
        :param time_col_name: 输出文件中时间列的名称
        """
        if keywords is None:
            keywords = []

        all_data = []

        for fpath in file_list:
            if not os.path.exists(fpath):
                print(f"Warning: File {fpath} not found.")
                continue

            try:
                # 默认读取第一个Sheet，不含表头，方便后续定位
                df_raw = pd.read_excel(fpath, header=None)
                
                extracted_row = {}
                
                # 假设时间信息在文件名中，或者在表格里的特定位置
                # 这里为了演示，我们尝试在表格中找 'Date' 或 'Time' 关键字，找不到则用文件名
                # 实际业务中通常需要指定时间的单元格位置
                time_val = self._find_time(df_raw, fpath)
                extracted_row[time_col_name] = time_val

                if orientation == 'vertical':
                    # 竖向模式：假设第一列是Key，后续列是Value
                    # 将第一列转为字典查找
                    temp_dict = dict(zip(df_raw[0].astype(str), df_raw[1]))
                    for k in keywords:
                        extracted_row[k] = temp_dict.get(k, None)

                elif orientation == 'horizontal':
                    # 横向模式：假设第一行是Key，第二行是Value
                    headers = df_raw.iloc[0].astype(str).tolist()
                    values = df_raw.iloc[1].tolist()
                    temp_dict = dict(zip(headers, values))
                    for k in keywords:
                        extracted_row[k] = temp_dict.get(k, None)
                
                all_data.append(extracted_row)

            except Exception as e:
                print(f"Error processing {fpath}: {e}")

        # 生成DataFrame并排序
        result_df = pd.DataFrame(all_data)
        
        # 确保时间列在第一列
        cols = [time_col_name] + [c for c in result_df.columns if c != time_col_name]
        result_df = result_df[cols]
        
        # 尝试将时间列转为标准时间格式以便排序
        result_df[time_col_name] = pd.to_datetime(result_df[time_col_name], errors='ignore')
        result_df = result_df.sort_values(by=time_col_name)

        # 导出
        result_df.to_excel(output_file, index=False)
        print(f"Data extracted to {output_file}")
        return result_df

    def _find_time(self, df, filename):
        """辅助函数：尝试寻找时间，找不到则返回文件名中的日期或是当前时间"""
        # 简单策略：遍历前几行几列寻找看起来像日期的格子（此处简化处理）
        # 实际逻辑：如果表格里有 '报告期' 字段，取其值
        # 这里为了演示通用性，如果找不到直接返回文件名
        import re
        # 尝试从文件名提取 YYYY-MM-DD
        match = re.search(r'\d{4}-\d{2}-\d{2}', filename)
        if match:
            return match.group(0)
        return "Unknown Time"