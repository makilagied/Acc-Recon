"""
Bank Statement Reconciliation Module
Matches transactions between Bank Statement and CBS Statement
"""

import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Dict, Tuple, Optional
import difflib


class ReconciliationEngine:
    """Engine for reconciling bank statements with CBS statements"""
    
    def __init__(self):
        self.bank_df = None
        self.cbs_df = None
        self.matched_pairs = []
        self.unmatched_bank = []
        self.unmatched_cbs = []
        
    def load_bank_statement(self, file_path, file_type: str = 'auto', skip_rows: int = None) -> pd.DataFrame:
        """Load bank statement from CSV or Excel file
        
        Args:
            file_path: File path (str) or file-like object (BytesIO)
            file_type: 'csv', 'excel', or 'auto' (default: 'auto')
            skip_rows: Number of rows to skip (for header rows). If None, auto-detect.
        """
        try:
            # Determine file type
            if file_type == 'auto':
                if hasattr(file_path, 'name'):
                    # File-like object with name attribute
                    file_name = file_path.name.lower()
                    file_type = 'csv' if file_name.endswith('.csv') else 'excel'
                elif isinstance(file_path, str):
                    # String path
                    file_type = 'csv' if file_path.lower().endswith('.csv') else 'excel'
                else:
                    file_type = 'excel'  # Default to excel for file-like objects
            
            # Auto-detect header row for CSV files
            if skip_rows is None and file_type == 'csv':
                skip_rows = self._detect_header_row(file_path)
            if skip_rows is None and file_type == 'excel':
                skip_rows = self._detect_excel_header_row(file_path)
            
            # Read file based on type
            if file_type == 'csv':
                # Use more flexible CSV reading to handle inconsistent field counts
                try:
                    if skip_rows:
                        df = pd.read_csv(
                            file_path, 
                            skiprows=skip_rows,
                            on_bad_lines='skip',  # Skip problematic lines
                            encoding='utf-8',
                            quotechar='"',
                            skipinitialspace=True
                        )
                    else:
                        df = pd.read_csv(
                            file_path,
                            on_bad_lines='skip',  # Skip problematic lines
                            encoding='utf-8',
                            quotechar='"',
                            skipinitialspace=True
                        )
                except TypeError:
                    # Older pandas versions don't have on_bad_lines
                    if skip_rows:
                        df = pd.read_csv(file_path, skiprows=skip_rows, error_bad_lines=False, warn_bad_lines=False, encoding='utf-8')
                    else:
                        df = pd.read_csv(file_path, error_bad_lines=False, warn_bad_lines=False, encoding='utf-8')
            else:
                if skip_rows:
                    df = pd.read_excel(file_path, skiprows=skip_rows)
                else:
                    df = pd.read_excel(file_path)
            
            # Standardize column names (case-insensitive)
            df.columns = df.columns.str.strip().str.lower()
            # Fix merged columns: forward-fill empty/Unnamed headers and make names unique
            df = self._fix_merged_column_headers(df)
            
            # Handle separate Credit/Debit columns - create net amount column
            df = self._process_amount_columns(df)
            
            self.bank_df = df
            return df
        except Exception as e:
            raise Exception(f"Error loading bank statement: {str(e)}")
    
    def _detect_header_row(self, file_path) -> int:
        """Detect the header row in CSV file (skip account info rows)"""
        try:
            lines = []
            
            # Read first 20 lines to find header
            if isinstance(file_path, str):
                with open(file_path, 'r', encoding='utf-8') as f:
                    lines = [f.readline() for _ in range(20)]
            else:
                # File-like object - need to handle BytesIO
                current_pos = file_path.tell()
                file_path.seek(0)
                
                for _ in range(20):
                    line = file_path.readline()
                    if isinstance(line, bytes):
                        line = line.decode('utf-8', errors='ignore')
                    if not line:
                        break
                    lines.append(line)
                
                file_path.seek(current_pos)  # Restore original position
            
            # Look for common column header patterns
            header_keywords = ['transaction date', 'value date', 'date', 'amount', 'credit', 'debit', 'description', 'reference']
            
            for i, line in enumerate(lines):
                if not line:
                    continue
                line_lower = line.lower()
                # Check if line contains multiple header keywords
                matches = sum(1 for keyword in header_keywords if keyword in line_lower)
                if matches >= 3:  # If 3+ keywords found, likely the header row
                    return i
            
            return 0  # Default to first row if not found
        except Exception as e:
            # If detection fails, return 0 (no skip)
            return 0
    
    def _detect_excel_header_row(self, file_path) -> int:
        """Detect the header row in Excel (skip title/metadata rows). Looks for a row with date, reference, debit/credit, description."""
        try:
            # Read first 30 rows to find header
            df_peek = pd.read_excel(file_path, header=None, nrows=30)
            header_keywords = [
                'txn date', 'value date', 'date', 'transaction date',
                'debit', 'credit', 'amount',
                'reference', 'description', 'narration',
                'balance'
            ]
            for i in range(min(30, len(df_peek))):
                row_str = ' '.join(str(c).lower() for c in df_peek.iloc[i].tolist() if pd.notna(c) and str(c).strip())
                matches = sum(1 for kw in header_keywords if kw in row_str)
                if matches >= 3:
                    return i
            return 0
        except Exception:
            return 0
    
    def _fix_merged_column_headers(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle merged cells/columns: forward-fill empty or 'Unnamed' header cells, then make names unique."""
        cols = list(df.columns)
        if not cols:
            return df
        
        def is_blank_or_unnamed(c) -> bool:
            if c is None or (isinstance(c, float) and pd.isna(c)):
                return True
            s = str(c).strip().lower()
            return s == '' or s.startswith('unnamed')
        
        # Forward-fill: blank or Unnamed columns get the previous column name (from merged cell)
        filled = [cols[0] if not is_blank_or_unnamed(cols[0]) else 'column_0']
        for i in range(1, len(cols)):
            if is_blank_or_unnamed(cols[i]):
                filled.append(filled[-1])
            else:
                filled.append(cols[i])
        
        # Make unique: duplicate names get _1, _2, ... so we don't lose columns
        seen: Dict[str, int] = {}
        unique = []
        for name in filled:
            base = name
            if base in seen:
                seen[base] += 1
                unique.append(f"{base}_{seen[base]}")
            else:
                seen[base] = 0
                unique.append(base)
        
        df = df.copy()
        df.columns = unique
        return df
    
    def _process_amount_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Process Credit and Debit columns to create a net amount column"""
        # Check for separate credit/debit columns (with or without "amount" in name)
        credit_col = None
        debit_col = None
        
        for col in df.columns:
            col_lower = col.lower().strip()
            if 'credit' in col_lower and ('amount' in col_lower or col_lower == 'credit'):
                credit_col = col
            elif 'debit' in col_lower and ('amount' in col_lower or col_lower == 'debit'):
                debit_col = col
        
        # If both credit and debit exist, create net amount
        if credit_col and debit_col:
            # Normalize amounts
            credit_vals = df[credit_col].apply(self.normalize_amount)
            debit_vals = df[debit_col].apply(self.normalize_amount)
            # Net amount = Credit - Debit
            df['_net_amount'] = credit_vals - debit_vals
        elif credit_col:
            # Only credit column
            df['_net_amount'] = df[credit_col].apply(self.normalize_amount)
        elif debit_col:
            # Only debit column (negative for debits)
            df['_net_amount'] = -df[debit_col].apply(self.normalize_amount)
        
        return df
    
    def load_cbs_statement(self, file_path, file_type: str = 'auto', skip_rows: int = None) -> pd.DataFrame:
        """Load CBS statement from CSV or Excel file

        Args:
            file_path: File path (str) or file-like object (BytesIO)
            file_type: 'csv', 'excel', or 'auto' (default: 'auto')
            skip_rows: Number of rows to skip (for header rows). If None, auto-detect.
        """
        try:
            # Determine file type
            if file_type == 'auto':
                if hasattr(file_path, 'name'):
                    # File-like object with name attribute
                    file_name = file_path.name.lower()
                    file_type = 'csv' if file_name.endswith('.csv') else 'excel'
                elif isinstance(file_path, str):
                    # String path
                    file_type = 'csv' if file_path.lower().endswith('.csv') else 'excel'
                else:
                    file_type = 'excel'  # Default to excel for file-like objects
            
            # Auto-detect header row
            if skip_rows is None and file_type == 'csv':
                skip_rows = self._detect_header_row(file_path)
            if skip_rows is None and file_type == 'excel':
                skip_rows = self._detect_excel_header_row(file_path)
            
            # Read file based on type
            if file_type == 'csv':
                # Use more flexible CSV reading to handle inconsistent field counts
                try:
                    if skip_rows:
                        df = pd.read_csv(
                            file_path, 
                            skiprows=skip_rows,
                            on_bad_lines='skip',  # Skip problematic lines
                            encoding='utf-8',
                            quotechar='"',
                            skipinitialspace=True
                        )
                    else:
                        df = pd.read_csv(
                            file_path,
                            on_bad_lines='skip',  # Skip problematic lines
                            encoding='utf-8',
                            quotechar='"',
                            skipinitialspace=True
                        )
                except TypeError:
                    # Older pandas versions don't have on_bad_lines
                    if skip_rows:
                        df = pd.read_csv(file_path, skiprows=skip_rows, error_bad_lines=False, warn_bad_lines=False, encoding='utf-8')
                    else:
                        df = pd.read_csv(file_path, error_bad_lines=False, warn_bad_lines=False, encoding='utf-8')
            else:
                if skip_rows:
                    df = pd.read_excel(file_path, skiprows=skip_rows)
                else:
                    df = pd.read_excel(file_path)
            
            # Standardize column names (case-insensitive)
            df.columns = df.columns.str.strip().str.lower()
            # Fix merged columns: forward-fill empty/Unnamed headers and make names unique
            df = self._fix_merged_column_headers(df)
            
            # Handle separate Credit/Debit columns - create net amount column
            df = self._process_amount_columns(df)
            
            self.cbs_df = df
            return df
        except Exception as e:
            raise Exception(f"Error loading CBS statement: {str(e)}")
    
    def _apply_credit_debit_columns(self, df: pd.DataFrame, credit_col: Optional[str], debit_col: Optional[str]) -> pd.DataFrame:
        """Recompute _net_amount from selected credit/debit columns. If both None, leave _net_amount as is."""
        df = df.copy()
        if credit_col is None and debit_col is None:
            return df
        if credit_col is not None and credit_col not in df.columns:
            return df
        if debit_col is not None and debit_col not in df.columns:
            return df
        if credit_col and debit_col:
            df['_net_amount'] = df[credit_col].apply(self.normalize_amount) - df[debit_col].apply(self.normalize_amount)
        elif credit_col:
            df['_net_amount'] = df[credit_col].apply(self.normalize_amount)
        else:
            df['_net_amount'] = -df[debit_col].apply(self.normalize_amount)
        return df
    
    def set_bank_amount_columns(self, credit_col: Optional[str] = None, debit_col: Optional[str] = None) -> None:
        """Set which columns to use for credit and debit on bank statement. Recomputes _net_amount. Pass None to use auto-detected."""
        if self.bank_df is None:
            return
        self.bank_df = self._apply_credit_debit_columns(self.bank_df, credit_col, debit_col)
    
    def set_cbs_amount_columns(self, credit_col: Optional[str] = None, debit_col: Optional[str] = None) -> None:
        """Set which columns to use for credit and debit on CBS statement. Recomputes _net_amount."""
        if self.cbs_df is None:
            return
        self.cbs_df = self._apply_credit_debit_columns(self.cbs_df, credit_col, debit_col)
    
    def detect_columns(self, df: pd.DataFrame) -> Dict[str, str]:
        """Auto-detect common column names for amount, date, value_date, reference, description"""
        detected = {
            'amount': None,
            'date': None,
            'value_date': None,
            'reference': None,
            'description': None
        }
        
        # Check for _net_amount first (created from credit/debit columns)
        if '_net_amount' in df.columns:
            detected['amount'] = '_net_amount'
        
        # Common column name patterns (ordered by priority)
        amount_patterns = ['amount', 'amt', 'value', 'transaction_amount', 'balance', 'net_amount']
        date_patterns = ['date', 'transaction_date', 'value_date', 'posting_date']
        value_date_patterns = ['value_date', 'value date']
        # Reference patterns - more specific first (check these in a separate pass)
        ref_patterns_priority = ['internal reference', 'transaction_id', 'reference number']
        ref_patterns_general = ['reference', 'ref', 'cheque_no', 'cheque_number']
        # Note: 'id' is too generic, only match if it's part of a more specific pattern
        desc_patterns = ['description', 'desc', 'narration', 'particulars', 'remarks', 'details']
        
        # First pass: check priority reference patterns
        for col in df.columns:
            col_lower = col.lower()
            if not detected['reference'] and any(pattern in col_lower for pattern in ref_patterns_priority):
                detected['reference'] = col
        
        # Second pass: check other columns
        for col in df.columns:
            col_lower = col.lower()
            
            # Skip _net_amount as we already checked it
            if col == '_net_amount':
                continue
            
            if not detected['amount'] and any(pattern in col_lower for pattern in amount_patterns):
                detected['amount'] = col
            if not detected['date'] and any(pattern in col_lower for pattern in date_patterns):
                detected['date'] = col
            if not detected['value_date'] and any(pattern in col_lower for pattern in value_date_patterns):
                detected['value_date'] = col
            # Check general reference patterns (if priority didn't match)
            if not detected['reference'] and any(pattern in col_lower for pattern in ref_patterns_general):
                detected['reference'] = col
            # Check for 'id' only if it's in a compound name (not just 'id')
            if not detected['reference'] and 'id' in col_lower and len(col_lower.split()) > 1:
                # Check if it's a meaningful ID column (not just 'id' alone)
                if 'transaction' in col_lower or 'reference' in col_lower or 'depositor' in col_lower:
                    detected['reference'] = col
            if not detected['description'] and any(pattern in col_lower for pattern in desc_patterns):
                detected['description'] = col
        
        return detected
    
    def normalize_amount(self, amount) -> float:
        """Normalize amount values: remove comma thousand separators, keep decimals only.
        One file may use commas (e.g. 1,234,567.89), another may not (1234567.89)."""
        if pd.isna(amount):
            return 0.0
        
        if isinstance(amount, str):
            s = amount.strip()
            # Remove comma thousand separators and spaces so decimals are preserved
            s = s.replace(',', '').replace(' ', '')
            # Remove common currency symbols
            for sym in ('$', '₹', '€', '£', 'TZS', 'USD'):
                s = s.replace(sym, '')
            try:
                return float(s)
            except ValueError:
                return 0.0
        
        # Numbers from Excel/CSV (may already be float)
        try:
            return float(amount)
        except (TypeError, ValueError):
            return 0.0
    
    def normalize_date(self, date_val) -> Optional[datetime]:
        """Normalize date values"""
        if pd.isna(date_val):
            return None
        
        if isinstance(date_val, datetime):
            return date_val
        
        if isinstance(date_val, str):
            date_val = date_val.strip()
            # Try common date formats (with and without hyphens, e.g. "01 Jan 2026" and "05-JAN-2026")
            formats = [
                '%d %b %Y',      # 01 Jan 2026
                '%d-%b-%Y',      # 05-JAN-2026 (Excel / bank statements)
                '%d %B %Y',      # 01 January 2026
                '%d-%B-%Y',      # 05-JANUARY-2026
                '%Y-%m-%d',      # 2026-01-01
                '%d-%m-%Y',      # 01-01-2026
                '%m/%d/%Y',      # 01/01/2026
                '%d/%m/%Y',      # 01/01/2026
                '%Y/%m/%d',      # 2026/01/01
                '%d.%m.%Y',      # 01.01.2026
            ]
            for fmt in formats:
                try:
                    return datetime.strptime(date_val, fmt)
                except:
                    continue
        
        try:
            return pd.to_datetime(date_val)
        except:
            return None
    
    def fuzzy_match_string(self, str1: str, str2: str, threshold: float = 0.8) -> bool:
        """Check if two strings are similar using fuzzy matching"""
        if pd.isna(str1) or pd.isna(str2):
            return False
        
        str1 = str(str1).lower().strip()
        str2 = str(str2).lower().strip()
        
        if str1 == str2:
            return True
        
        similarity = difflib.SequenceMatcher(None, str1, str2).ratio()
        return similarity >= threshold
    
    def reconcile(self, 
                  amount_tolerance: float = 0.01,
                  date_tolerance_days: int = 2,
                  match_by_reference: bool = True,
                  match_by_amount_date: bool = True,
                  match_by_description: bool = False,
                  fuzzy_match: bool = True,
                  bank_credit_is_cbs_debit: bool = True) -> Dict:
        """
        Perform reconciliation between bank and CBS statements.
        
        When bank_credit_is_cbs_debit is True (default): bank credit = CBS debit, so amounts
        are matched as bank_amount ≈ -cbs_amount (same absolute amount, opposite sign).
        
        Parameters:
        - amount_tolerance: Maximum difference in amounts to consider a match
        - date_tolerance_days: Maximum days difference (value date or transaction date) to consider a match
        - match_by_reference: Match transactions by reference number
        - match_by_amount_date: Match by amount and date
        - match_by_description: Match by description (fuzzy)
        - fuzzy_match: Use fuzzy matching for descriptions
        - bank_credit_is_cbs_debit: If True, bank credit matches CBS debit (amounts compared as bank vs -CBS)
        """
        if self.bank_df is None or self.cbs_df is None:
            raise Exception("Please load both bank and CBS statements first")
        
        # Detect columns
        bank_cols = self.detect_columns(self.bank_df)
        cbs_cols = self.detect_columns(self.cbs_df)
        
        # Prepare dataframes with normalized columns
        bank_df = self.bank_df.copy()
        cbs_df = self.cbs_df.copy()
        
        # Add normalized amount and date columns
        if bank_cols['amount']:
            bank_df['_norm_amount'] = bank_df[bank_cols['amount']].apply(self.normalize_amount)
        if bank_cols['date']:
            bank_df['_norm_date'] = bank_df[bank_cols['date']].apply(self.normalize_date)
        if bank_cols.get('value_date'):
            bank_df['_norm_value_date'] = bank_df[bank_cols['value_date']].apply(self.normalize_date)
            bank_df['_norm_match_date'] = bank_df['_norm_value_date'].fillna(bank_df.get('_norm_date'))
        else:
            bank_df['_norm_match_date'] = bank_df.get('_norm_date', pd.Series(dtype=object))
        if cbs_cols['amount']:
            cbs_df['_norm_amount'] = cbs_df[cbs_cols['amount']].apply(self.normalize_amount)
        if cbs_cols['date']:
            cbs_df['_norm_date'] = cbs_df[cbs_cols['date']].apply(self.normalize_date)
        if cbs_cols.get('value_date'):
            cbs_df['_norm_value_date'] = cbs_df[cbs_cols['value_date']].apply(self.normalize_date)
            cbs_df['_norm_match_date'] = cbs_df['_norm_value_date'].fillna(cbs_df.get('_norm_date'))
        else:
            cbs_df['_norm_match_date'] = cbs_df.get('_norm_date', pd.Series(dtype=object))
        
        def amount_match(bank_amt: float, cbs_amt: float) -> Tuple[bool, float]:
            """Return (is_match, difference). When bank_credit_is_cbs_debit, match bank_amt to -cbs_amt."""
            if bank_credit_is_cbs_debit:
                diff = abs(bank_amt + cbs_amt)
            else:
                diff = abs(bank_amt - cbs_amt)
            return (diff <= amount_tolerance, diff)
        
        # Track matched indices
        matched_bank_indices = set()
        matched_cbs_indices = set()
        matches = []
        
        # Strategy 1: Match by Reference Number (exact match)
        if match_by_reference and bank_cols['reference'] and cbs_cols['reference']:
            for bank_idx, bank_row in bank_df.iterrows():
                if bank_idx in matched_bank_indices:
                    continue
                
                bank_ref = str(bank_row[bank_cols['reference']]).strip() if not pd.isna(bank_row[bank_cols['reference']]) else ""
                
                if bank_ref:
                    for cbs_idx, cbs_row in cbs_df.iterrows():
                        if cbs_idx in matched_cbs_indices:
                            continue
                        
                        cbs_ref = str(cbs_row[cbs_cols['reference']]).strip() if not pd.isna(cbs_row[cbs_cols['reference']]) else ""
                        
                        if bank_ref == cbs_ref and bank_ref:
                            ok, diff = amount_match(bank_row['_norm_amount'], cbs_row['_norm_amount'])
                            if ok:
                                matches.append({
                                    'bank_index': bank_idx,
                                    'cbs_index': cbs_idx,
                                    'match_type': 'Reference',
                                    'bank_amount': bank_row['_norm_amount'],
                                    'cbs_amount': cbs_row['_norm_amount'],
                                    'difference': diff
                                })
                                matched_bank_indices.add(bank_idx)
                                matched_cbs_indices.add(cbs_idx)
                                break
        
        # Strategy 2: Match by Amount and Date (using value date when available)
        if match_by_amount_date:
            for bank_idx, bank_row in bank_df.iterrows():
                if bank_idx in matched_bank_indices:
                    continue
                
                bank_amount = bank_row['_norm_amount']
                bank_date = bank_row['_norm_match_date']
                if pd.isna(bank_date) or bank_date is None:
                    continue
                
                for cbs_idx, cbs_row in cbs_df.iterrows():
                    if cbs_idx in matched_cbs_indices:
                        continue
                    
                    cbs_amount = cbs_row['_norm_amount']
                    cbs_date = cbs_row['_norm_match_date']
                    if pd.isna(cbs_date) or cbs_date is None:
                        continue
                    
                    ok, amount_diff = amount_match(bank_amount, cbs_amount)
                    if not ok:
                        continue
                    
                    date_diff = abs((bank_date - cbs_date).days)
                    if date_diff <= date_tolerance_days:
                        matches.append({
                            'bank_index': bank_idx,
                            'cbs_index': cbs_idx,
                            'match_type': 'Amount+Date',
                            'bank_amount': bank_amount,
                            'cbs_amount': cbs_amount,
                            'difference': amount_diff,
                            'date_difference_days': date_diff
                        })
                        matched_bank_indices.add(bank_idx)
                        matched_cbs_indices.add(cbs_idx)
                        break
        
        # Strategy 3: Match by Description (fuzzy)
        if match_by_description and bank_cols['description'] and cbs_cols['description']:
            for bank_idx, bank_row in bank_df.iterrows():
                if bank_idx in matched_bank_indices:
                    continue
                
                bank_desc = str(bank_row[bank_cols['description']]) if not pd.isna(bank_row[bank_cols['description']]) else ""
                bank_amount = bank_row['_norm_amount']
                
                for cbs_idx, cbs_row in cbs_df.iterrows():
                    if cbs_idx in matched_cbs_indices:
                        continue
                    
                    cbs_desc = str(cbs_row[cbs_cols['description']]) if not pd.isna(cbs_row[cbs_cols['description']]) else ""
                    cbs_amount = cbs_row['_norm_amount']
                    
                    ok, diff = amount_match(bank_amount, cbs_amount)
                    if not ok:
                        continue
                    
                    if fuzzy_match:
                        if self.fuzzy_match_string(bank_desc, cbs_desc):
                            matches.append({
                                'bank_index': bank_idx,
                                'cbs_index': cbs_idx,
                                'match_type': 'Description',
                                'bank_amount': bank_amount,
                                'cbs_amount': cbs_amount,
                                'difference': diff
                            })
                            matched_bank_indices.add(bank_idx)
                            matched_cbs_indices.add(cbs_idx)
                            break
                    else:
                        if bank_desc.lower().strip() == cbs_desc.lower().strip():
                            matches.append({
                                'bank_index': bank_idx,
                                'cbs_index': cbs_idx,
                                'match_type': 'Description',
                                'bank_amount': bank_amount,
                                'cbs_amount': cbs_amount,
                                'difference': diff
                            })
                            matched_bank_indices.add(bank_idx)
                            matched_cbs_indices.add(cbs_idx)
                            break
        
        # Store results
        self.matched_pairs = matches
        
        # Get unmatched transactions
        self.unmatched_bank = bank_df[~bank_df.index.isin(matched_bank_indices)].copy()
        self.unmatched_cbs = cbs_df[~cbs_df.index.isin(matched_cbs_indices)].copy()
        
        # Prepare summary
        total_bank = len(bank_df)
        total_cbs = len(cbs_df)
        matched_count = len(matches)
        unmatched_bank_count = len(self.unmatched_bank)
        unmatched_cbs_count = len(self.unmatched_cbs)
        
        # Calculate totals
        bank_total = bank_df['_norm_amount'].sum()
        cbs_total = cbs_df['_norm_amount'].sum()
        matched_bank_total = sum(m['bank_amount'] for m in matches)
        matched_cbs_total = sum(m['cbs_amount'] for m in matches)
        
        summary = {
            'total_bank_transactions': total_bank,
            'total_cbs_transactions': total_cbs,
            'matched_count': matched_count,
            'unmatched_bank_count': unmatched_bank_count,
            'unmatched_cbs_count': unmatched_cbs_count,
            'match_percentage': (matched_count / max(total_bank, total_cbs) * 100) if max(total_bank, total_cbs) > 0 else 0,
            'bank_total': bank_total,
            'cbs_total': cbs_total,
            'matched_bank_total': matched_bank_total,
            'matched_cbs_total': matched_cbs_total,
            'difference': abs(bank_total - cbs_total),
            'bank_columns': bank_cols,
            'cbs_columns': cbs_cols
        }
        
        return summary
    
    def get_matched_details(self) -> pd.DataFrame:
        """Get detailed view of matched transactions"""
        if not self.matched_pairs:
            return pd.DataFrame()
        
        details = []
        for match in self.matched_pairs:
            bank_row = self.bank_df.iloc[match['bank_index']]
            cbs_row = self.cbs_df.iloc[match['cbs_index']]
            
            detail = {
                'Match Type': match['match_type'],
                'Bank Amount': match['bank_amount'],
                'CBS Amount': match['cbs_amount'],
                'Difference': match['difference']
            }
            
            # Add all bank columns with prefix
            for col in self.bank_df.columns:
                detail[f'Bank_{col}'] = bank_row[col]
            
            # Add all CBS columns with prefix
            for col in self.cbs_df.columns:
                detail[f'CBS_{col}'] = cbs_row[col]
            
            details.append(detail)
        
        return pd.DataFrame(details)

