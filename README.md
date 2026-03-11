# Bank Statement Reconciliation Tool

A comprehensive tool for automatically reconciling bank statements against CBS (Core Banking System) statements. This application provides an intuitive web interface for uploading statements, configuring matching parameters, and analyzing reconciliation results.

## Developer

**Erick D. Makilagi**  
GitHub: [@makilagied](https://github.com/makilagied)

## Features

- 📁 **Multi-format Support**: Upload CSV and Excel (XLS/XLSX) files
- 🔍 **Smart Column Detection**: Automatically detects amount, date, reference, and description columns
- 🎯 **Multiple Matching Strategies**:
  - Reference Number matching (exact)
  - Amount + Date matching
  - Description matching (with fuzzy matching option)
- 📊 **Visual Analytics**: Interactive charts and graphs for reconciliation insights
- 📥 **Export Results**: Download matched and unmatched transactions as CSV
- ⚙️ **Configurable Tolerance**: Adjustable amount and date tolerance settings

## Installation

1. **Clone or download this repository**

2. **Install required dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

### Running the Application

Start the Streamlit application:
```bash
streamlit run app.py
```

The application will open in your default web browser at `http://localhost:8501`

### Step-by-Step Guide

1. **Upload Bank Statement**
   - Click "Upload Bank Statement" in the sidebar
   - Select your bank statement file (CSV or Excel)
   - The system will automatically detect column types

2. **Upload CBS Statement**
   - Click "Upload CBS Statement" in the sidebar
   - Select your CBS statement file (CSV or Excel)
   - The system will automatically detect column types

3. **Configure Reconciliation Settings**
   - **Amount Tolerance**: Maximum difference in amounts to consider a match (default: 0.01)
   - **Date Tolerance**: Maximum days difference to consider a match (default: 2 days)
   - **Matching Strategies**: Enable/disable different matching methods:
     - Match by Reference Number
     - Match by Amount + Date
     - Match by Description (Fuzzy)

4. **Run Reconciliation**
   - Click the "🔄 Run Reconciliation" button
   - Wait for the process to complete

5. **Review Results**
   - View summary metrics and visualizations
   - Check detailed results in tabs:
     - **Matched Transactions**: Successfully matched pairs
     - **Unmatched Bank**: Bank transactions without matches
     - **Unmatched CBS**: CBS transactions without matches
     - **Summary Report**: Complete reconciliation statistics

6. **Export Results**
   - Download any result set as CSV using the download buttons

## File Format Requirements

### Supported Formats
- CSV files (`.csv`)
- Excel files (`.xlsx`, `.xls`)

### Column Detection

The tool automatically detects common column names. It looks for:

- **Amount**: `amount`, `amt`, `value`, `transaction_amount`, `debit`, `credit`, `balance`
- **Date**: `date`, `transaction_date`, `value_date`, `posting_date`
- **Reference**: `reference`, `ref`, `transaction_id`, `cheque_no`, `cheque_number`, `id`
- **Description**: `description`, `desc`, `narration`, `particulars`, `remarks`, `details`

### Sample File Structure

**Bank Statement:**
```
Date,Amount,Reference,Description
2024-01-15,5000.00,CHQ001,Payment to Supplier
2024-01-16,2500.00,CHQ002,Office Rent
```

**CBS Statement:**
```
Transaction_Date,Transaction_Amount,Cheque_Number,Narration
2024-01-15,5000.00,CHQ001,Payment to Supplier
2024-01-16,2500.00,CHQ002,Office Rent
```

## Matching Logic

### 1. Reference Number Matching
- Exact match on reference/transaction ID
- Verifies amount match within tolerance
- Highest priority matching method

### 2. Amount + Date Matching
- Matches transactions with similar amounts (within tolerance)
- Date must be within specified days
- Used when reference numbers don't match

### 3. Description Matching (Fuzzy)
- Compares transaction descriptions
- Uses fuzzy string matching (80% similarity threshold)
- Requires amount match within tolerance

## Reconciliation Results

The tool provides:

- **Match Statistics**: Total matched, unmatched counts, and percentages
- **Amount Analysis**: Total amounts, differences, and matched amounts
- **Visual Charts**: Pie charts and bar graphs for quick insights
- **Detailed Reports**: Complete transaction-level details
- **Export Options**: CSV downloads for all result sets

## Troubleshooting

### Common Issues

1. **"Error loading file"**
   - Ensure file is not corrupted
   - Check file format (CSV or Excel)
   - Verify file is not password protected

2. **"No columns detected"**
   - Check column names match common patterns
   - Ensure amount and date columns exist
   - Review detected columns in the sidebar

3. **"Low match percentage"**
   - Adjust amount tolerance if amounts are slightly different
   - Increase date tolerance if dates vary
   - Enable description matching for better results
   - Check data quality and formatting

4. **"Date parsing errors"**
   - Ensure dates are in standard formats (YYYY-MM-DD, DD-MM-YYYY, etc.)
   - Check for mixed date formats in the same column

## Technical Details

### Dependencies
- `streamlit`: Web UI framework
- `pandas`: Data manipulation and analysis
- `numpy`: Numerical operations
- `openpyxl`: Excel file reading
- `xlrd`: Legacy Excel file support
- `plotly`: Interactive visualizations

### Architecture
- **reconciliation.py**: Core reconciliation engine with matching logic
- **app.py**: Streamlit UI application
- Modular design for easy extension

## Future Enhancements

Potential improvements:
- Support for additional file formats (PDF, JSON)
- Machine learning-based matching
- Batch processing for multiple files
- Custom column mapping interface
- Historical reconciliation tracking
- Email report generation

## License

This tool is provided as-is for reconciliation purposes.

## Credits

Developed by **Erick D. Makilagi**.  
GitHub: [github.com/makilagied](https://github.com/makilagied) · [☕ Buy me a coffee](https://snippe.me/pay/makilagied)

## Support

For issues or questions, please review the troubleshooting section or check the code comments for implementation details.

