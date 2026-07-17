"""
DOCX 문서 생성 모듈
시사스터디 양식에 맞춰 Word 문서를 생성합니다.
python-docx를 사용하여 Pretendard 폰트 기반의 2열 테이블 레이아웃을 구현합니다.
"""

import os
from datetime import datetime
from docx import Document
from docx.shared import Pt, Cm, RGBColor, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml


# ─── 폰트 설정 상수 ───
FONT_EXTRA_LIGHT = "Pretendard ExtraLight"
FONT_SEMI_BOLD = "Pretendard SemiBold"
FONT_EXTRA_BOLD = "Pretendard ExtraBold"

COLOR_NAVY = RGBColor(0x00, 0x20, 0x60)  # #002060
COLOR_BLACK = RGBColor(0x00, 0x00, 0x00)

# ─── 테이블 너비 (DXA 단위) ───
TABLE_WIDTH = 10485
COL_LEFT_WIDTH = 2547
COL_RIGHT_WIDTH = 7938


def _set_font(run, font_name: str, size_pt: float, color: RGBColor = COLOR_BLACK, bold: bool = False):
    """run에 폰트 스타일을 적용합니다."""
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.font.color.rgb = color
    run.bold = bold
    # 한글 폰트 설정
    r = run._element
    rPr = r.find(qn("w:rPr"))
    if rPr is None:
        rPr = parse_xml(f"<w:rPr {nsdecls('w')}/>")
        r.insert(0, rPr)
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = parse_xml(f"<w:rFonts {nsdecls('w')}/>")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rFonts.set(qn("w:eastAsia"), font_name)


def _add_styled_paragraph(cell, text: str, font_name: str, size_pt: float,
                          color: RGBColor = COLOR_BLACK, bold: bool = False,
                          space_after: int = 0, space_before: int = 0):
    """셀에 스타일이 적용된 단락을 추가합니다."""
    para = cell.add_paragraph()
    para.paragraph_format.space_after = Pt(space_after)
    para.paragraph_format.space_before = Pt(space_before)
    para.paragraph_format.line_spacing = 1.15

    if text:
        run = para.add_run(text)
        _set_font(run, font_name, size_pt, color, bold)

    return para


def _set_cell_border(cell, **kwargs):
    """셀 테두리를 설정합니다."""
    tc = cell._tc
    tcPr = tc.find(qn("w:tcPr"))
    if tcPr is None:
        tcPr = parse_xml(f"<w:tcPr {nsdecls('w')}/>")
        tc.insert(0, tcPr)
    tcBorders = parse_xml(f"<w:tcBorders {nsdecls('w')}/>")
    for edge, val in kwargs.items():
        element = parse_xml(
            f'<w:{edge} {nsdecls("w")} w:val="{val.get("val", "single")}" '
            f'w:sz="{val.get("sz", 4)}" w:space="0" '
            f'w:color="{val.get("color", "auto")}"/>'
        )
        tcBorders.append(element)
    tcPr.append(tcBorders)


def build_docx(content: dict, generation: str, name: str, output_dir: str) -> str:
    """
    Gemini가 생성한 콘텐츠를 시사스터디 양식에 맞는 docx 파일로 변환합니다.

    Args:
        content: Gemini가 생성한 구조화된 JSON 콘텐츠
        generation: 기수 (예: "38기")
        name: 이름 (예: "홍길동")
        output_dir: 출력 디렉토리 경로

    Returns:
        생성된 파일 경로
    """
    doc = Document()

    # ─── 페이지 설정 (A4) ───
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.5)
    section.bottom_margin = Cm(1.5)
    section.left_margin = Cm(1.5)
    section.right_margin = Cm(1.5)

    # ─── 기수/이름 (우측 정렬) ───
    header_para = doc.add_paragraph()
    header_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header_para.paragraph_format.space_after = Pt(6)
    run = header_para.add_run(f"{generation} {name}")
    _set_font(run, FONT_EXTRA_LIGHT, 11)

    # ─── 메인 테이블 (2열 레이아웃) ───
    table = doc.add_table(rows=1, cols=2)
    table.autofit = False

    # 테이블 너비 설정
    tbl = table._tbl
    tblPr = tbl.find(qn("w:tblPr"))
    if tblPr is None:
        tblPr = parse_xml(f"<w:tblPr {nsdecls('w')}/>")
        tbl.insert(0, tblPr)
    tblW = parse_xml(f'<w:tblW {nsdecls("w")} w:w="{TABLE_WIDTH}" w:type="dxa"/>')
    # 기존 tblW 제거 후 추가
    existing_tblW = tblPr.find(qn("w:tblW"))
    if existing_tblW is not None:
        tblPr.remove(existing_tblW)
    tblPr.append(tblW)

    # 테이블 테두리 설정 (상단/하단만 진한 선)
    tblBorders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="12" w:space="0" w:color="002060"/>'
        f'  <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:bottom w:val="single" w:sz="12" w:space="0" w:color="002060"/>'
        f'  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:insideV w:val="single" w:sz="4" w:space="0" w:color="002060"/>'
        f'</w:tblBorders>'
    )
    existing_borders = tblPr.find(qn("w:tblBorders"))
    if existing_borders is not None:
        tblPr.remove(existing_borders)
    tblPr.append(tblBorders)

    # 열 너비 설정
    tblGrid = tbl.find(qn("w:tblGrid"))
    if tblGrid is None:
        tblGrid = parse_xml(f"<w:tblGrid {nsdecls('w')}/>")
        tbl.append(tblGrid)
    for child in list(tblGrid):
        tblGrid.remove(child)
    gridCol1 = parse_xml(f'<w:gridCol {nsdecls("w")} w:w="{COL_LEFT_WIDTH}"/>')
    gridCol2 = parse_xml(f'<w:gridCol {nsdecls("w")} w:w="{COL_RIGHT_WIDTH}"/>')
    tblGrid.append(gridCol1)
    tblGrid.append(gridCol2)

    # 셀 너비 설정
    row = table.rows[0]
    left_cell = row.cells[0]
    right_cell = row.cells[1]

    for cell, width in [(left_cell, COL_LEFT_WIDTH), (right_cell, COL_RIGHT_WIDTH)]:
        tc = cell._tc
        tcPr = tc.find(qn("w:tcPr"))
        if tcPr is None:
            tcPr = parse_xml(f"<w:tcPr {nsdecls('w')}/>")
            tc.insert(0, tcPr)
        tcW = parse_xml(f'<w:tcW {nsdecls("w")} w:w="{width}" w:type="dxa"/>')
        existing_tcW = tcPr.find(qn("w:tcW"))
        if existing_tcW is not None:
            tcPr.remove(existing_tcW)
        tcPr.append(tcW)

    # ─── 좌측 셀: Keywords ───
    _build_left_column(left_cell, content)

    # ─── 우측 셀: 본문 ───
    _build_right_column(right_cell, content)

    # ─── 파일 저장 ───
    os.makedirs(output_dir, exist_ok=True)
    date_str = datetime.now().strftime("%y%m%d")
    safe_title = content.get("title", "보고서").replace(" ", "_").replace("/", "_")
    filename = f"{date_str}_{safe_title}.docx"
    filepath = os.path.join(output_dir, filename)
    doc.save(filepath)

    return filepath


def _build_left_column(cell, content: dict):
    """좌측 Keywords 칼럼을 구성합니다."""
    # 기존 빈 단락 제거
    for para in cell.paragraphs:
        p = para._element
        p.getparent().remove(p)

    # "Keywords" 헤더
    _add_styled_paragraph(cell, "Keywords", FONT_SEMI_BOLD, 11, COLOR_BLACK, space_after=8)

    # 빈 줄
    _add_styled_paragraph(cell, "", FONT_SEMI_BOLD, 11, space_after=2)

    # 각 섹션의 키워드
    sections = content.get("sections", [])
    for i, section in enumerate(sections):
        keyword_name = section.get("keyword_name", "")
        keyword_desc = section.get("keyword_description", "")

        # 키워드 이름 (SemiBold 11pt)
        _add_styled_paragraph(cell, keyword_name, FONT_SEMI_BOLD, 11, COLOR_BLACK, space_after=2)

        # 키워드 설명 (ExtraLight 10pt)
        _add_styled_paragraph(cell, keyword_desc, FONT_EXTRA_LIGHT, 10, COLOR_BLACK, space_after=8)

        # 섹션 간 빈 줄 (마지막 제외)
        if i < len(sections) - 1:
            _add_styled_paragraph(cell, "", FONT_EXTRA_LIGHT, 10, space_after=2)


def _build_right_column(cell, content: dict):
    """우측 본문 칼럼을 구성합니다."""
    # 기존 빈 단락 제거
    for para in cell.paragraphs:
        p = para._element
        p.getparent().remove(p)

    # ─── 제목 (ExtraBold 24pt, Navy) ───
    title = content.get("title", "제목 없음")
    _add_styled_paragraph(cell, title, FONT_EXTRA_BOLD, 24, COLOR_NAVY, space_after=12)

    # ─── 섹션별 본문 ───
    sections = content.get("sections", [])
    for i, section in enumerate(sections):
        subtitle = section.get("subtitle", "")
        paragraphs = section.get("content_paragraphs", [])
        references = section.get("reference_links", [])

        # 소제목 (SemiBold 12pt, Navy)
        _add_styled_paragraph(cell, subtitle, FONT_SEMI_BOLD, 12, COLOR_NAVY, space_before=8, space_after=4)

        # 세부 내용 (ExtraLight 11pt)
        for para_text in paragraphs:
            _add_styled_paragraph(cell, para_text, FONT_EXTRA_LIGHT, 11, COLOR_BLACK, space_after=4)

        # 참고사이트
        if references:
            _add_styled_paragraph(cell, "참고사이트:", FONT_SEMI_BOLD, 11, COLOR_BLACK, space_after=2)
            for ref in references:
                src_name = ref.get("source_name", "")
                url = ref.get("url", "")
                line = f"• {src_name}"
                if url:
                    line += f"\n  → {url}"
                _add_styled_paragraph(cell, line, FONT_EXTRA_LIGHT, 10, COLOR_BLACK, space_after=2)
            _add_styled_paragraph(cell, "", FONT_EXTRA_LIGHT, 10, space_after=6)

        # 섹션 간 빈 줄
        if i < len(sections) - 1:
            _add_styled_paragraph(cell, "", FONT_EXTRA_LIGHT, 10, space_after=4)

    # ─── 참고 차트/데이터 링크 ───
    chart_refs = content.get("chart_references", [])
    if chart_refs:
        _add_styled_paragraph(cell, "", FONT_EXTRA_LIGHT, 10, space_after=2)
        _add_styled_paragraph(cell, "참고 차트 및 데이터", FONT_SEMI_BOLD, 12, COLOR_NAVY, space_before=8, space_after=4)
        for ref in chart_refs:
            desc = ref.get("description", "")
            source = ref.get("suggested_source", "")
            url = ref.get("url", "")
            line = f"• {desc}"
            if source:
                line += f" ({source})"
            if url:
                line += f"\n  → {url}"
            _add_styled_paragraph(cell, line, FONT_EXTRA_LIGHT, 10, COLOR_BLACK, space_after=2)

    # ─── 인사이트 ───
    insight = content.get("insight", "")
    if insight:
        _add_styled_paragraph(cell, "", FONT_EXTRA_LIGHT, 10, space_after=2)
        _add_styled_paragraph(cell, "인사이트", FONT_SEMI_BOLD, 12, COLOR_NAVY, space_before=8, space_after=4)
        _add_styled_paragraph(cell, insight, FONT_EXTRA_LIGHT, 11, COLOR_BLACK, space_after=8)

    # ─── 출처 및 참고문헌 ───
    sources = content.get("sources", [])
    if sources:
        _add_styled_paragraph(cell, "출처 및 참고문헌", FONT_SEMI_BOLD, 12, COLOR_NAVY, space_before=8, space_after=4)
        for src in sources:
            _add_styled_paragraph(cell, src, FONT_EXTRA_LIGHT, 11, COLOR_BLACK, space_after=2)
