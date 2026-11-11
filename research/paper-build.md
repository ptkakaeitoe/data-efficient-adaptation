# Revised paper build

The manuscript preserves the main experiment exp-6996d73ccece and the two explicitly exploratory validation attempts, exp-4806632d2eb0 and exp-f23a4b3ade19. The reserved 160-article holdout remains unused. The formatting revision does not change research prose, results, or table data.

## Rebuild and verify

Use the bundled document Python runtime with python-docx, lxml, and pypdf.

1. Run `research/build_paper.py --final`. It builds from the supplied reference, removes unrelated template content, saves the content-only build as `research/paper_work/formatting/source.docx`, and applies `research/format_paper.py`.
2. Render the canonical DOCX with the installed documents skill `render_docx.py`, using a fresh output directory and `--emit_pdf`.
3. Run `research/map_format_pages.py <rendered PDF>` to record the displayed page labels for every heading and caption. These labels, rather than physical PDF page indexes, populate `research/paper-format-pages.json`.
4. Run `research/format_paper.py research/paper_work/formatting/source.docx` again, then render into a new directory. Repeat mapping and rendering if pagination changes.
5. Inspect every page PNG at full resolution. Run `research/verify_paper_format.py research/paper_work/formatting/source.docx <final rendered PDF>`. This checks exact prose/table preservation, all cached page references, every internal PDF navigation link, and preserved package parts. It writes the canonical PDF with page labels matching the printed footers and records `paper-format-verification.json`.

The checked revision has 34 physical pages: an unnumbered cover, preliminary pages i–iv, and body pages 1–29. The contents has 41 entries; the list of tables has all nine captions. Each has a separate styled paragraph, right-aligned dotted leaders, a bookmark link, and a cached page-reference field.

## Editing in Word

The contents and table list are real Word TOC fields with verified cached results. They do not silently update when content is edited. After editing, right-click each list and choose Update Field, then Update entire table. Recheck pagination before exporting a new PDF. Microsoft Word field refresh was not executed in this revision; layout and cached references were checked through the bundled LibreOffice renderer. Table labels remain the established chapter-based labels, including Table B.1; review those labels if tables are added, removed, or reordered.

Original Chapter 1, the supplied reference, and version1 remain unchanged. Submission still requires the author's review and compliance with course AI-disclosure requirements.
