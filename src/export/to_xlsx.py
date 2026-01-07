from pathlib import Path


def export_template_xlsx(out_path: Path, currency: str = "KZT", horizon_months: int = 12) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.comments import Comment
    except Exception as exc:
        raise SystemExit("openpyxl is required to export to .xlsx") from exc

    wb = Workbook()
    ws_readme = wb.active
    ws_readme.title = "README"
    ws_inputs = wb.create_sheet("Inputs")
    ws_monthly = wb.create_sheet("Monthly")
    ws_loan = wb.create_sheet("Loan Schedule")
    ws_summary = wb.create_sheet("Summary")

    bold = Font(bold=True)
    input_fill = PatternFill(start_color="FFF9CC", end_color="FFF9CC", fill_type="solid")

    # README
    ws_readme["A1"] = "Финансовый шаблон"
    ws_readme["A1"].font = bold
    ws_readme["A3"] = (
        "Это шаблон. Введите свои допущения на листе «Inputs». "
        "Остальные листы пересчитаются автоматически."
    )
    ws_readme["A5"] = "Не изменяйте формулы на листах «Monthly», «Loan Schedule» и «Summary»."

    # Inputs
    ws_inputs["A1"] = "ВВОД ПОЛЬЗОВАТЕЛЯ (редактируйте желтые ячейки)"
    ws_inputs["A1"].font = bold
    ws_inputs["A2"] = "Редактируйте только выделенные ячейки. Формулы на других листах не меняйте."

    row = 4
    ws_inputs[f"A{row}"] = "Общие параметры"
    ws_inputs[f"A{row}"].font = bold
    row += 1

    def add_input(label, value="", number_format=None, add_comment=True):
        nonlocal row
        ws_inputs[f"A{row}"] = label
        cell = ws_inputs[f"B{row}"]
        cell.value = value
        cell.fill = input_fill
        if number_format:
            cell.number_format = number_format
        if add_comment:
            cell.comment = Comment("Ввод пользователя", "template")
        row += 1
        return cell.coordinate

    currency_cell = add_input("Валюта", currency)
    start_month_cell = add_input("Стартовый месяц (ГГГГ-ММ)", "")
    horizon_cell = add_input("Горизонт (мес.)", horizon_months)
    tax_cell = add_input("Ставка НДС/налога", 0, "0.00%")
    other_var_cell = add_input("Доля прочих переменных затрат", 0, "0.00%")
    starting_cash_cell = add_input("Стартовые деньги", 0, "#,##0")

    row += 1
    ws_inputs[f"A{row}"] = "Драйверы продаж (до 10 строк)"
    ws_inputs[f"A{row}"].font = bold
    row += 1

    headers = ["Линейка/услуга", "Цена за единицу", "Ед. в месяц", "Рост %", "Перем. затраты/ед."]
    for col, h in enumerate(headers, start=1):
        cell = ws_inputs.cell(row=row, column=col)
        cell.value = h
        cell.font = bold
    row += 1

    sales_start = row
    for _ in range(10):
        ws_inputs.cell(row=row, column=1).value = ""
        for col in range(2, 6):
            cell = ws_inputs.cell(row=row, column=col)
            cell.value = 0
            cell.fill = input_fill
            cell.comment = Comment("Ввод пользователя", "template")
        row += 1
    sales_end = row - 1

    row += 1
    ws_inputs[f"A{row}"] = "Постоянные расходы (в месяц)"
    ws_inputs[f"A{row}"].font = bold
    row += 1

    fixed_labels = ["Аренда", "Зарплаты", "Коммунальные", "Маркетинг", "Прочее"]
    fixed_start = row
    for label in fixed_labels:
        ws_inputs[f"A{row}"] = label
        cell = ws_inputs[f"B{row}"]
        cell.value = 0
        cell.fill = input_fill
        cell.number_format = "#,##0"
        cell.comment = Comment("Ввод пользователя", "template")
        row += 1
    fixed_end = row - 1

    row += 1
    ws_inputs[f"A{row}"] = "Разовые затраты (CAPEX/запуск)"
    ws_inputs[f"A{row}"].font = bold
    row += 1
    capex_headers = ["Статья", "Месяц №", "Сумма"]
    for col, h in enumerate(capex_headers, start=1):
        cell = ws_inputs.cell(row=row, column=col)
        cell.value = h
        cell.font = bold
    row += 1
    capex_start = row
    for _ in range(6):
        ws_inputs.cell(row=row, column=1).value = ""
        m_cell = ws_inputs.cell(row=row, column=2)
        m_cell.value = 0
        m_cell.fill = input_fill
        m_cell.comment = Comment("Ввод пользователя", "template")
        c_cell = ws_inputs.cell(row=row, column=3)
        c_cell.value = 0
        c_cell.fill = input_fill
        c_cell.number_format = "#,##0"
        c_cell.comment = Comment("Ввод пользователя", "template")
        row += 1
    capex_end = row - 1

    row += 1
    ws_inputs[f"A{row}"] = "Финансирование (опционально)"
    ws_inputs[f"A{row}"].font = bold
    row += 1
    equity_cell = add_input("Собственные средства (месяц 1)", 0, "#,##0")
    loan_principal_cell = add_input("Сумма кредита", 0, "#,##0")
    loan_rate_cell = add_input("Ставка кредита, годовая", 0, "0.00%")
    loan_term_cell = add_input("Срок кредита (мес.)", 0)
    loan_start_cell = add_input("Месяц старта кредита №", 1)

    ws_inputs.freeze_panes = "A5"
    ws_inputs.column_dimensions["A"].width = 30
    ws_inputs.column_dimensions["B"].width = 18
    ws_inputs.column_dimensions["C"].width = 16
    ws_inputs.column_dimensions["D"].width = 14
    ws_inputs.column_dimensions["E"].width = 18

    # Data validation
    dv_rate = DataValidation(type="decimal", operator="between", formula1=0, formula2=1, allow_blank=True)
    dv_month = DataValidation(type="whole", operator="between", formula1=1, formula2=horizon_months, allow_blank=True)
    ws_inputs.add_data_validation(dv_rate)
    ws_inputs.add_data_validation(dv_month)
    dv_rate.add(ws_inputs[tax_cell])
    dv_rate.add(ws_inputs[other_var_cell])
    dv_rate.add(ws_inputs[loan_rate_cell])
    for r in range(sales_start, sales_end + 1):
        dv_rate.add(ws_inputs.cell(row=r, column=4))
    for r in range(capex_start, capex_end + 1):
        dv_month.add(ws_inputs.cell(row=r, column=2))
    dv_month.add(ws_inputs[loan_start_cell])

    # Monthly
    monthly_headers = [
        "Месяц",
        "Итого ед.",
        "Выручка",
        "Себестоимость",
        "Валовая прибыль",
        "Постоянные расходы",
        "Переменные расходы",
        "EBITDA",
        "НДС/налог",
        "CAPEX",
        "Платеж по кредиту",
        "Чистый поток",
        "Остаток денег",
    ]
    ws_monthly.append(monthly_headers)
    for col in range(1, len(monthly_headers) + 1):
        cell = ws_monthly.cell(row=1, column=col)
        cell.font = bold
        ws_monthly.column_dimensions[chr(64 + col)].width = 16
    ws_monthly.freeze_panes = "A2"

    for m in range(1, horizon_months + 1):
        r = m + 1
        ws_monthly.cell(row=r, column=1).value = m

        units_formula = (
            f"=SUMPRODUCT(Inputs!$C${sales_start}:$C${sales_end},"
            f"(1+Inputs!$D${sales_start}:$D${sales_end})^(A{r}-1))"
        )
        revenue_formula = (
            f"=SUMPRODUCT(Inputs!$B${sales_start}:$B${sales_end},"
            f"Inputs!$C${sales_start}:$C${sales_end},"
            f"(1+Inputs!$D${sales_start}:$D${sales_end})^(A{r}-1))"
        )
        cogs_formula = (
            f"=SUMPRODUCT(Inputs!$E${sales_start}:$E${sales_end},"
            f"Inputs!$C${sales_start}:$C${sales_end},"
            f"(1+Inputs!$D${sales_start}:$D${sales_end})^(A{r}-1))"
        )

        ws_monthly.cell(row=r, column=2).value = units_formula
        ws_monthly.cell(row=r, column=3).value = revenue_formula
        ws_monthly.cell(row=r, column=4).value = cogs_formula
        ws_monthly.cell(row=r, column=5).value = f"=C{r}-D{r}"
        ws_monthly.cell(row=r, column=6).value = f"=SUM(Inputs!$B${fixed_start}:$B${fixed_end})"
        ws_monthly.cell(row=r, column=7).value = f"=C{r}*Inputs!{other_var_cell}"
        ws_monthly.cell(row=r, column=8).value = f"=E{r}-F{r}-G{r}"
        ws_monthly.cell(row=r, column=9).value = f"=C{r}*Inputs!{tax_cell}"
        ws_monthly.cell(row=r, column=10).value = (
            f"=SUMIF(Inputs!$B${capex_start}:$B${capex_end},A{r},Inputs!$C${capex_start}:$C${capex_end})"
        )
        ws_monthly.cell(row=r, column=11).value = f"=IFERROR(VLOOKUP(A{r},'Loan Schedule'!$A$2:$F${horizon_months+1},4,FALSE),0)"
        ws_monthly.cell(row=r, column=12).value = (
            f"=H{r}-I{r}-J{r}-K{r}"
            f"+IF(A{r}=1,Inputs!{equity_cell},0)"
            f"+IF(A{r}=1,Inputs!{loan_principal_cell},0)"
        )
        ws_monthly.cell(row=r, column=13).value = (
            f"=IF(A{r}=1,Inputs!{starting_cash_cell}+L{r},M{r-1}+L{r})"
        )

    for col in range(3, 13):
        for r in range(2, horizon_months + 2):
            ws_monthly.cell(row=r, column=col).number_format = "#,##0"

    # Loan Schedule
    loan_headers = ["Месяц", "Начальный остаток", "Проценты", "Платеж", "Тело долга", "Конечный остаток"]
    ws_loan.append(loan_headers)
    for col in range(1, len(loan_headers) + 1):
        cell = ws_loan.cell(row=1, column=col)
        cell.font = bold
        ws_loan.column_dimensions[chr(64 + col)].width = 18
    ws_loan.freeze_panes = "A2"

    for m in range(1, horizon_months + 1):
        r = m + 1
        ws_loan.cell(row=r, column=1).value = m
        if m == 1:
            ws_loan.cell(row=r, column=2).value = (
                f"=IF(A{r}>=Inputs!{loan_start_cell},Inputs!{loan_principal_cell},0)"
            )
        else:
            ws_loan.cell(row=r, column=2).value = f"=IF(A{r}>=Inputs!{loan_start_cell},F{r-1},0)"
        ws_loan.cell(row=r, column=3).value = f"=B{r}*Inputs!{loan_rate_cell}/12"
        ws_loan.cell(row=r, column=4).value = (
            f"=IF(A{r}>=Inputs!{loan_start_cell},-PMT(Inputs!{loan_rate_cell}/12,Inputs!{loan_term_cell},Inputs!{loan_principal_cell}),0)"
        )
        ws_loan.cell(row=r, column=5).value = f"=D{r}-C{r}"
        ws_loan.cell(row=r, column=6).value = f"=MAX(B{r}-E{r},0)"
        for col in range(2, 7):
            ws_loan.cell(row=r, column=col).number_format = "#,##0"

    # Summary
    ws_summary["A1"] = "Показатель"
    ws_summary["B1"] = "Значение"
    ws_summary["A1"].font = bold
    ws_summary["B1"].font = bold

    ws_summary["A2"] = "Итого выручка"
    ws_summary["B2"] = f"=SUM(Monthly!C2:C{horizon_months+1})"
    ws_summary["A3"] = "Итого валовая прибыль"
    ws_summary["B3"] = f"=SUM(Monthly!E2:E{horizon_months+1})"
    ws_summary["A4"] = "Валовая маржа %"
    ws_summary["B4"] = f"=IFERROR(B3/B2,0)"
    ws_summary["A5"] = "Итого EBITDA"
    ws_summary["B5"] = f"=SUM(Monthly!H2:H{horizon_months+1})"
    ws_summary["A6"] = "Маржа EBITDA %"
    ws_summary["B6"] = f"=IFERROR(B5/B2,0)"
    ws_summary["A7"] = "Итого чистый поток"
    ws_summary["B7"] = f"=SUM(Monthly!L2:L{horizon_months+1})"
    ws_summary["A8"] = "Остаток денег на конец"
    ws_summary["B8"] = f"=Monthly!M{horizon_months+1}"
    ws_summary["A9"] = "Месяц окупаемости"
    ws_summary["B9"] = "Н/Д"

    ws_summary["B2"].number_format = "#,##0"
    ws_summary["B3"].number_format = "#,##0"
    ws_summary["B5"].number_format = "#,##0"
    ws_summary["B7"].number_format = "#,##0"
    ws_summary["B8"].number_format = "#,##0"
    ws_summary["B4"].number_format = "0.0%"
    ws_summary["B6"].number_format = "0.0%"

    ws_summary.column_dimensions["A"].width = 28
    ws_summary.column_dimensions["B"].width = 20

    wb.save(out_path)
