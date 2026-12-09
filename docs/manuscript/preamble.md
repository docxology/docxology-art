# LaTeX preamble

The template's PDF route extracts the `latex` block below and injects it before
`\begin{document}`. The fonts are the Latin Modern files shipped with TeX Live,
so the build has no machine-specific font path.

```latex
% XeLaTeX-safe preamble. Latin Modern is part of the TeX distribution.
\usepackage{fontspec}
\defaultfontfeatures{Ligatures=TeX}

\setmainfont{lmroman10-regular.otf}[
  BoldFont       = lmroman10-bold.otf,
  ItalicFont     = lmroman10-italic.otf,
  BoldItalicFont = lmroman10-bolditalic.otf
]

\setsansfont{lmsans10-regular.otf}[
  BoldFont       = lmsans10-bold.otf,
  ItalicFont     = lmsans10-oblique.otf,
  BoldItalicFont = lmsans10-boldoblique.otf
]

\setmonofont{lmmono10-regular.otf}[
  ItalicFont     = lmmono10-italic.otf
]

\usepackage[margin=1in]{geometry}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{hyperref}

\hypersetup{
  colorlinks = true,
  linkcolor  = black,
  citecolor  = black,
  urlcolor   = blue
}
```
