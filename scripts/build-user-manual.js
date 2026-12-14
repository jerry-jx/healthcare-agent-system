#!/usr/bin/env node
/** 把 docs/06-user-manual.md 转换成 Word 手册（docx-js）。 */
const fs = require("fs");
const path = require("path");

const {
  Document,
  Packer,
  Paragraph,
  TextRun,
  Table,
  TableRow,
  TableCell,
  Header,
  Footer,
  AlignmentType,
  BorderStyle,
  WidthType,
  ShadingType,
  HeadingLevel,
  LevelFormat,
  PageNumber,
} = require("docx");

const ROOT = path.resolve(__dirname, "..");
const mdPath = path.join(ROOT, "docs", "06-user-manual.md");
const outPath = path.join(ROOT, "docs", "康养智能体系统-用户使用手册.docx");

const cjkFont = "PingFang SC";
const asciiFont = "Arial";

const BODY = 22; // half-points
const H1 = 36;
const H2 = 30;
const H3 = 26;

const baseRun = (text, opts = {}) =>
  new TextRun({
    text,
    size: opts.size ?? BODY,
    bold: !!opts.bold,
    italics: !!opts.italics,
    color: opts.color,
    font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
  });

/** 解析 **bold**、`code`、普通文本为 run 数组。 */
function parseInline(text) {
  const runs = [];
  let rest = text;
  while (rest.length > 0) {
    // 先匹配 **...**（bold）
    const bold = rest.match(/^\*\*(.+?)\*\*/);
    if (bold) {
      const innerRuns = parseInline(bold[1]);
      runs.push(...innerRuns.map((r) => ({ ...r, bold: true })));
      rest = rest.slice(bold[0].length);
      continue;
    }
    // 匹配 `code`
    const code = rest.match(/^`([^`]+)`/);
    if (code) {
      runs.push(
        new TextRun({
          text: code[1],
          size: BODY - 2,
          font: { ascii: "Menlo", hAnsi: "Menlo", eastAsia: cjkFont },
          color: "065F46",
        })
      );
      rest = rest.slice(code[0].length);
      continue;
    }
    // 普通文本
    const m = rest.match(/^([^`*]+)/);
    if (m) {
      runs.push(baseRun(m[1]));
      rest = rest.slice(m[0].length);
      continue;
    }
    // 兜底（单独的 * 或 ` 不配对）
    runs.push(baseRun(rest[0]));
    rest = rest.slice(1);
  }
  return runs;
}

/** 构建一个 bullet 段落。 */
function bulletPara(text, ref, level) {
  return new Paragraph({
    numbering: { reference: ref, level },
    indent: { left: 360 + level * 360 },
    spacing: { after: 80 },
    children: parseInline(text),
  });
}

function numberPara(text, ref, level) {
  return new Paragraph({
    numbering: { reference: ref, level },
    indent: { left: 360 + level * 360 },
    spacing: { after: 80 },
    children: parseInline(text),
  });
}

/** 表格：解析 Markdown pipe table → docx Table。 */
function buildTable(headerRow, bodyRows) {
  const border = { style: BorderStyle.SINGLE, size: 1, color: "BFBFBF" };
  const borders = { top: border, bottom: border, left: border, right: border };
  // 内容宽度 = US Letter 12240 - 2880*2 边距 = 6480 DXA
  const contentWidth = 9026; // A4 默认
  const cols = headerRow.length;
  const colW = Math.floor(contentWidth / cols);
  const columnWidths = Array(cols).fill(colW);

  const makeCell = (text, isHeader) =>
    new TableCell({
      borders,
      width: { size: colW, type: WidthType.DXA },
      shading: isHeader
        ? { fill: "0E7490", type: ShadingType.CLEAR }
        : { type: ShadingType.CLEAR },
      margins: { top: 80, bottom: 80, left: 120, right: 120 },
      children: [
        new Paragraph({
          spacing: { after: 40 },
          children: parseInline(text).map((r) =>
            isHeader ? { ...r, bold: true, color: "FFFFFF" } : r
          ),
        }),
      ],
    });

  const rows = [];
  rows.push(
    new TableRow({
      cantSplit: true,
      children: headerRow.map((h) => makeCell(h, true)),
    })
  );
  for (const row of bodyRows) {
    rows.push(
      new TableRow({
        cantSplit: true,
        children: row.map((t) => makeCell(t, false)),
      })
    );
  }

  return new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    columnWidths,
    rows,
  });
}

/** 解析 Markdown 文本 → docx 子节点数组。 */
function parseMarkdown(md) {
  const lines = md.split(/\r?\n/);
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // 空行 → 跳过（docx 会自然换行）
    if (line.trim() === "") {
      i++;
      continue;
    }

    // 水平分割线
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(line.trim())) {
      out.push(
        new Paragraph({
          border: { bottom: { style: BorderStyle.SINGLE, size: 1, color: "CCCCCC" } },
          spacing: { before: 120, after: 120 },
          children: [new TextRun("")],
        })
      );
      i++;
      continue;
    }

    // 代码块 ```
    if (line.trim().startsWith("```")) {
      i++;
      const buf = [];
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        buf.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      for (const cl of buf) {
        out.push(
          new Paragraph({
            spacing: { after: 20 },
            indent: { left: 360 },
            shading: { fill: "F4F4F5", type: ShadingType.CLEAR },
            children: [
              new TextRun({
                text: cl,
                size: 20,
                font: { ascii: "Menlo", hAnsi: "Menlo", eastAsia: cjkFont },
                color: "1F2937",
              }),
            ],
          })
        );
      }
      continue;
    }

    // 标题
    const h1 = line.match(/^# (.+)$/);
    if (h1) {
      out.push(
        new Paragraph({
          heading: HeadingLevel.HEADING_1,
          spacing: { before: 360, after: 200 },
          children: parseInline(h1[1]),
        })
      );
      i++;
      continue;
    }
    const h2 = line.match(/^## (.+)$/);
    if (h2) {
      out.push(
        new Paragraph({
          heading: HeadingLevel.HEADING_2,
          spacing: { before: 300, after: 160 },
          children: parseInline(h2[1]),
        })
      );
      i++;
      continue;
    }
    const h3 = line.match(/^### (.+)$/);
    if (h3) {
      out.push(
        new Paragraph({
          heading: HeadingLevel.HEADING_3,
          spacing: { before: 240, after: 120 },
          children: parseInline(h3[1]),
        })
      );
      i++;
      continue;
    }

    // 表格：收集所有连续 pipe 行，跳过分隔行
    if (line.trim().startsWith("|")) {
      const header = line
        .trim()
        .slice(1, -1)
        .split("|")
        .map((s) => s.trim());
      i++;
      // 跳过 ---|--- 分隔行
      if (
        i < lines.length &&
        lines[i].trim().startsWith("|") &&
        lines[i].trim().replace(/[|\-\s:]/g, "").length === 0
      ) {
        i++;
      }
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(
          lines[i]
            .trim()
            .slice(1, -1)
            .split("|")
            .map((s) => s.trim())
        );
        i++;
      }
      out.push(buildTable(header, rows));
      continue;
    }

    // 引用 >
    const blockquote = line.match(/^>\s?(.*)$/);
    if (blockquote) {
      const runs = [];
      // 收集连续引用
      while (i < lines.length && /^>\s?/.test(lines[i])) {
        const t = lines[i].replace(/^>\s?/, "");
        if (runs.length > 0) runs.push(new TextRun({ text: "\n", size: BODY }));
        runs.push(...parseInline(t));
        i++;
      }
      out.push(
        new Paragraph({
          spacing: { before: 80, after: 80 },
          indent: { left: 360 },
          shading: { fill: "FEF3C7", type: ShadingType.CLEAR },
          children: runs,
        })
      );
      continue;
    }

    // 无序列表 - 或 *
    const bullet = line.match(/^(\s*)[-*]\s+(.+)$/);
    if (bullet) {
      const indent = Math.floor(bullet[1].length / 2);
      out.push(bulletPara(bullet[2], "bullets", indent));
      i++;
      continue;
    }

    // 有序列表 1.
    const num = line.match(/^(\s*)(\d+)\.\s+(.+)$/);
    if (num) {
      const indent = Math.floor(num[1].length / 2);
      out.push(numberPara(num[3], "numbers", indent));
      i++;
      continue;
    }

    // 普通段落
    out.push(
      new Paragraph({
        spacing: { after: 100, line: 320 },
        children: parseInline(line),
      })
    );
    i++;
  }
  return out;
}

function main() {
  const md = fs.readFileSync(mdPath, "utf8");
  const children = parseMarkdown(md);

  const doc = new Document({
    styles: {
      default: {
        document: {
          run: {
            font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
            size: BODY,
          },
        },
      },
      paragraphStyles: [
        {
          id: "Heading1",
          name: "Heading 1",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: {
            size: H1,
            bold: true,
            font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
            color: "0C4A6E",
          },
          paragraph: { spacing: { before: 360, after: 200 }, outlineLevel: 0, keepNext: false, keepLines: false },
        },
        {
          id: "Heading2",
          name: "Heading 2",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: {
            size: H2,
            bold: true,
            font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
            color: "075985",
          },
          paragraph: { spacing: { before: 300, after: 160 }, outlineLevel: 1, keepNext: false, keepLines: false },
        },
        {
          id: "Heading3",
          name: "Heading 3",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: {
            size: H3,
            bold: true,
            font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
            color: "0E7490",
          },
          paragraph: { spacing: { before: 240, after: 120 }, outlineLevel: 2, keepNext: false, keepLines: false },
        },
      ],
    },
    numbering: {
      config: [
        {
          reference: "bullets",
          levels: [
            {
              level: 0,
              format: LevelFormat.BULLET,
              text: "\u2022",
              alignment: AlignmentType.LEFT,
              style: { paragraph: { indent: { left: 720, hanging: 360 } } },
            },
            {
              level: 1,
              format: LevelFormat.BULLET,
              text: "\u25E6",
              alignment: AlignmentType.LEFT,
              style: { paragraph: { indent: { left: 1080, hanging: 360 } } },
            },
          ],
        },
        {
          reference: "numbers",
          levels: [
            {
              level: 0,
              format: LevelFormat.DECIMAL,
              text: "%1.",
              alignment: AlignmentType.LEFT,
              style: { paragraph: { indent: { left: 720, hanging: 360 } } },
            },
            {
              level: 1,
              format: LevelFormat.DECIMAL,
              text: "%1.%2.",
              alignment: AlignmentType.LEFT,
              style: { paragraph: { indent: { left: 1080, hanging: 360 } } },
            },
          ],
        },
      ],
    },
    sections: [
      {
        properties: {
          page: {
            size: { width: 11906, height: 16838 }, // A4
            margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 },
          },
        },
        headers: {
          default: new Header({
            children: [
              new Paragraph({
                alignment: AlignmentType.RIGHT,
                border: { bottom: { style: BorderStyle.SINGLE, size: 1, color: "CCCCCC" } },
                children: [
                  new TextRun({
                    text: "康养智能体系统 · 用户使用手册",
                    size: 18,
                    color: "64748B",
                    font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
                  }),
                ],
              }),
            ],
          }),
        },
        footers: {
          default: new Footer({
            children: [
              new Paragraph({
                alignment: AlignmentType.CENTER,
                children: [
                  new TextRun({
                    text: "第 ",
                    size: 18,
                    color: "64748B",
                    font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
                  }),
                  new TextRun({
                    children: [PageNumber.CURRENT],
                    size: 18,
                    color: "64748B",
                  }),
                  new TextRun({
                    text: " 页 / 共 ",
                    size: 18,
                    color: "64748B",
                    font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
                  }),
                  new TextRun({
                    children: [PageNumber.TOTAL_PAGES],
                    size: 18,
                    color: "64748B",
                  }),
                  new TextRun({
                    text: " 页",
                    size: 18,
                    color: "64748B",
                    font: { ascii: asciiFont, hAnsi: asciiFont, eastAsia: cjkFont },
                  }),
                ],
              }),
            ],
          }),
        },
        children,
      },
    ],
  });

  Packer.toBuffer(doc).then((buffer) => {
    fs.writeFileSync(outPath, buffer);
    console.log(`✅ 已生成：${outPath}`);
    console.log(`   大小：${(buffer.length / 1024).toFixed(1)} KB`);
  });
}

main();
