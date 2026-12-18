// Windows .NET Framework 4.x, C# 5. One encoded byte draws one Chinese phrase.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Globalization;
using System.IO;
using System.Text;

internal static class DockFont
{
    private const PixelFormat Format = PixelFormat.Format32bppArgb;
    private const int PageSize = 4096;
    private const int StartY = 800; // Fnt2.res reserves the top for vcr_30, vcr_40 and vcr_14.
    private const int TileWidth = 1016;
    private const int TileGap = 6;
    private const int CellGap = 3;
    private const int MinSize = 8;

    private static Rectangle InkBounds(Bitmap bmp, int width, int height)
    {
        int left = width, top = height, right = -1, bottom = -1;
        for (int y = 0; y < height; y++)
        {
            for (int x = 0; x < width; x++)
            {
                if (bmp.GetPixel(x, y).A <= 4) continue;
                left = Math.Min(left, x);
                right = Math.Max(right, x);
                top = Math.Min(top, y);
                bottom = Math.Max(bottom, y);
            }
        }
        if (right < left || bottom < top)
            throw new InvalidDataException("No visible text");
        if (right == width - 1 || bottom == height - 1)
            throw new InvalidDataException("Text exceeds the drawing area");
        return Rectangle.FromLTRB(left, top, right + 1, bottom + 1);
    }

    private static void DrawShadow(Bitmap cell, Bitmap source, Rectangle ink, int pad)
    {
        for (int y = 0; y < ink.Height; y++)
        {
            for (int x = 0; x < ink.Width; x++)
            {
                int alpha = source.GetPixel(ink.X + x, ink.Y + y).A;
                if (alpha != 0)
                    cell.SetPixel(x + 2, pad + y + 1, Color.FromArgb(alpha * 3 / 4, 0, 0, 0));
            }
        }
    }

    // Preserve the game's line height, shrinking only phrases that don't fit.
    private static Bitmap Render(string text, int size, bool bold, int lineHeight, bool shadow)
    {
        FontStyle style = bold ? FontStyle.Bold : FontStyle.Regular;
        for (int px = size; px >= MinSize; px--)
        {
            int width = checked(20 + (px + 3) * text.Length);
            int height = px * 2 + 12;
            if (width > PageSize)
                throw new InvalidDataException("Phrase too long: " + text);
            using (var bmp = new Bitmap(Math.Max(640, width), Math.Max(90, height), Format))
            using (var g = Graphics.FromImage(bmp))
            using (var font = new Font("Microsoft YaHei", px, style, GraphicsUnit.Pixel))
            using (var format = StringFormat.GenericTypographic)
            {
                if (!font.Name.Contains("YaHei") && !font.Name.Contains("\u96c5\u9ed1"))
                    throw new InvalidOperationException("Microsoft YaHei unavailable, found " + font.Name);
                g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                g.DrawString(text, font, Brushes.White, new PointF(4, 4), format);
                g.Flush();

                Rectangle ink = InkBounds(bmp, width, height);
                int spare = lineHeight - ink.Height - (shadow ? 1 : 0);
                if (spare < 0) continue;
                int pad = spare / 2;
                var cell = new Bitmap(ink.Width + 2, lineHeight, Format);
                if (shadow) DrawShadow(cell, bmp, ink, pad);
                using (var crop = bmp.Clone(ink, Format))
                using (var pen = Graphics.FromImage(cell))
                    pen.DrawImageUnscaled(crop, 1, pad);
                return cell;
            }
        }
        throw new InvalidDataException("Insufficient line height for " + text);
    }

    // layout.tsv: font, source x/y/w/h, line height, pixel size, page, then HHtext fields.
    // Copy the old rectangle verbatim so ASCII glyphs keep their relative coordinates.
    private static int WriteTile(string[] fields, Bitmap source, Graphics page, TextWriter result,
                                 int left, int top, Rectangle original, int width)
    {
        string key = fields[0];
        int lineHeight = int.Parse(fields[5], CultureInfo.InvariantCulture);
        int size = int.Parse(fields[6], CultureInfo.InvariantCulture);
        if (lineHeight < 1 || lineHeight > PageSize || size < MinSize || size > 128)
            throw new InvalidDataException(key + ": invalid font dimensions");
        bool shadow = key.Contains("shadow");
        bool bold = key.Contains("black") || key.Contains("bold") || size <= 14;
        int x = 2, y = original.Height + 4;
        if (top + y + lineHeight + CellGap >= PageSize)
            throw new InvalidDataException(key + ": tile exceeds atlas height");
        using (var tile = source.Clone(original, Format))
            page.DrawImageUnscaled(tile, left, top);

        var metrics = new StringBuilder();
        var used = new HashSet<byte>();
        for (int i = 8; i < fields.Length; i++)
        {
            byte code;
            if (fields[i].Length < 3 ||
                !byte.TryParse(fields[i].Substring(0, 2), NumberStyles.AllowHexSpecifier,
                               CultureInfo.InvariantCulture, out code) ||
                code < 0x80 || !used.Add(code))
                throw new InvalidDataException(key + ": invalid or duplicate code in " + fields[i]);
            using (var cell = Render(fields[i].Substring(2), size, bold, lineHeight, shadow))
            {
                if (2 + cell.Width + CellGap >= width)
                    throw new InvalidDataException(key + ": phrase exceeds tile width: " + fields[i]);
                if (x + cell.Width + CellGap >= width)
                {
                    x = 2;
                    y += lineHeight + CellGap;
                }
                if (top + y + lineHeight + CellGap >= PageSize)
                    throw new InvalidDataException(key + ": glyph exceeds atlas height");
                page.DrawImageUnscaled(cell, left + x, top + y);
                metrics.AppendFormat(CultureInfo.InvariantCulture, "{0}\t{1:X2}\t{2},{3},{4},{5},0,0",
                                     key, code, x, y, cell.Width, cell.Height).AppendLine();
                x += cell.Width + CellGap;
            }
        }
        int height = y + lineHeight + CellGap;
        result.WriteLine("{0}\tBOX\t{1},{2},{3},{4}", key, left, top, width, height);
        result.Write(metrics.ToString());
        return height;
    }

    private static void Compile(string root, string output)
    {
        string[] lines = File.ReadAllLines(Path.Combine(output, "layout.tsv"), Encoding.UTF8);
        if (lines.Length == 0) throw new InvalidDataException("Empty layout");
        using (var first = new Bitmap(Path.Combine(root, "Media/Tex/Fnt1.png")))
        using (var second = new Bitmap(Path.Combine(root, "Media/Tex/Fnt2.png")))
        using (var atlas = new Bitmap(PageSize, PageSize, Format))
        using (var page = Graphics.FromImage(atlas))
        using (var result = new StringWriter(CultureInfo.InvariantCulture))
        {
            if (second.Width > PageSize || second.Height > PageSize)
                throw new InvalidDataException("Fnt2 exceeds atlas size");
            page.CompositingMode = CompositingMode.SourceCopy;
            page.DrawImageUnscaled(second, 0, 0);
            int left = 4, top = StartY, bottom = StartY;
            var names = new HashSet<string>();
            foreach (string line in lines)
            {
                string[] fields = line.Split('\t');
                if (fields.Length < 9 || fields[0].Length == 0 || !names.Add(fields[0]))
                    throw new InvalidDataException("Invalid or duplicate layout row: " + fields[0]);
                if (fields[7] != "1" && fields[7] != "2")
                    throw new InvalidDataException(fields[0] + ": invalid source page");
                Bitmap source = fields[7] == "1" ? first : second;
                var rect = new Rectangle(int.Parse(fields[1]), int.Parse(fields[2]),
                                         int.Parse(fields[3]), int.Parse(fields[4]));
                if (rect.X < 0 || rect.Y < 0 || rect.Width <= 0 || rect.Height <= 0 ||
                    rect.Width > source.Width - rect.X || rect.Height > source.Height - rect.Y)
                    throw new InvalidDataException(fields[0] + ": source rectangle out of bounds");

                int width = Math.Max(TileWidth, rect.Width);
                if (4 + width >= PageSize)
                    throw new InvalidDataException(fields[0] + ": tile exceeds atlas width");
                if (left + width >= PageSize)
                {
                    left = 4;
                    top = bottom + TileGap;
                }
                int height = WriteTile(fields, source, page, result, left, top, rect, width);
                bottom = Math.Max(bottom, top + height);
                left += width + TileGap;
            }
            page.Flush();
            atlas.Save(Path.Combine(output, "HFCnDock.png"), ImageFormat.Png);
            File.WriteAllText(Path.Combine(output, "metrics.tsv"), result.ToString(), new UTF8Encoding(false));
            Console.WriteLine("Font atlas height used: {0} of {1}", bottom, PageSize);
        }
    }

    private static int Main(string[] args)
    {
        try
        {
            if (args.Length != 2)
                throw new ArgumentException("Usage: DockFont.exe <game-root> <work-directory>");
            Compile(args[0], args[1]);
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.GetType().Name + " " + error.Message);
            return 1;
        }
    }
}
