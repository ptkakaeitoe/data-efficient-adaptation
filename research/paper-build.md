# Version 1 paper build

This manuscript records exp-6996d73ccece only. Preserve version1/ when developing later experiments. It is not evidence for later methods.

Run research/build_paper.py --final with a Python installation containing python-docx, lxml and pypdf. It reads the original supplied template in Downloads, paper-chapters.txt, literature-review.txt, literature.json, paper-pages.json, and original experiment artifacts. The cleanup helper runs automatically to remove unrelated template content.

Render the canonical DOCX using the installed documents skill render_docx.py with --emit_pdf. After substantive changes, run research/map_paper_pages.py with the render directory name under paper_work, copy paper_work/pages.json to research/paper-pages.json, rebuild, rerender, and verify the page map is stable. Inspect every rendered page before replacing the canonical PDF.

Version 1 has 31 pages, five chapters, 14 references and eight tables. Original Chapter 1 and supplied reference are unchanged. Contents page numbers count physical PDF pages, as in the supplied template. Submission requires author review and compliance with course AI-disclosure rules.
