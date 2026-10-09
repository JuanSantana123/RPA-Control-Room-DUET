using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using MigraDoc.DocumentObjectModel;
using MigraDoc.DocumentObjectModel.Tables;
using MigraDoc.Rendering;
using PdfSharp.Drawing;
using PdfSharp.Pdf.IO;

namespace Savannaz.Lion.Setup;

public interface ILionInstallationSummaryPdfWriter
{
    Task<string> WriteAsync(LionInstallationSummary summary, string destination, CancellationToken cancellationToken);
}

public sealed class LionInstallationSummaryPdfWriter : ILionInstallationSummaryPdfWriter
{
    public const string FileName = "SAVANNAZ-Lion-Installation-Summary.pdf";

    public Task<string> WriteAsync(LionInstallationSummary summary, string destination, CancellationToken cancellationToken)
    {
        cancellationToken.ThrowIfCancellationRequested();
        Directory.CreateDirectory(destination);
        var finalPath = Path.Combine(destination, FileName);
        var temporaryPath = Path.Combine(destination, $".{Guid.NewGuid():N}.tmp");
        try
        {
            var document = BuildDocument(summary);
            var renderer = new PdfDocumentRenderer { Document = document };
            renderer.RenderDocument();
            DrawBrandMark(renderer.PdfDocument.Pages[0]);
            renderer.PdfDocument.Info.Title = "SAVANNAZ Lion - Resumo da instalação";
            renderer.PdfDocument.Info.Subject = "Horizon Circuit - Registro técnico da implantação";
            renderer.PdfDocument.Info.Author = "SAVANNAZ";
            renderer.PdfDocument.Save(temporaryPath);
            cancellationToken.ThrowIfCancellationRequested();

            using (var verification = PdfReader.Open(temporaryPath, PdfDocumentOpenMode.Import))
            {
                if (verification.PageCount < 1) throw new InvalidDataException("O resumo PDF não contém páginas.");
                if (!string.Equals(verification.Info.Title, "SAVANNAZ Lion - Resumo da instalação", StringComparison.Ordinal))
                    throw new InvalidDataException("Os metadados do resumo PDF não foram preservados.");
            }
            File.Move(temporaryPath, finalPath, overwrite: true);
            return Task.FromResult(finalPath);
        }
        finally
        {
            try { File.Delete(temporaryPath); } catch (IOException) { }
        }
    }

    private static Document BuildDocument(LionInstallationSummary summary)
    {
        var document = new Document();
        document.Info.Title = "SAVANNAZ Lion - Resumo da instalação";
        document.Info.Subject = "Horizon Circuit - Registro técnico da implantação";
        document.Info.Author = "SAVANNAZ";
        DefineStyles(document);

        var section = document.AddSection();
        section.PageSetup.PageFormat = PageFormat.A4;
        section.PageSetup.TopMargin = Unit.FromCentimeter(1.6);
        section.PageSetup.BottomMargin = Unit.FromCentimeter(1.7);
        section.PageSetup.LeftMargin = Unit.FromCentimeter(1.7);
        section.PageSetup.RightMargin = Unit.FromCentimeter(1.7);
        AddFooter(section, summary.Reference);

        var brand = section.AddTable();
        brand.Borders.Visible = false;
        brand.AddColumn(Unit.FromCentimeter(2.1));
        brand.AddColumn(Unit.FromCentimeter(14.8));
        var brandRow = brand.AddRow();
        brandRow.Height = Unit.FromCentimeter(1.25);
        brandRow.Cells[0].Shading.Color = Color.Parse("#EFF5F2");
        brandRow.Cells[0].VerticalAlignment = VerticalAlignment.Center;
        brandRow.Cells[0].AddParagraph();
        var title = brandRow.Cells[1].AddParagraph("SAVANNAZ Lion");
        title.Style = "SavannazTitle";
        var subtitle = brandRow.Cells[1].AddParagraph("Resumo da instalação");
        subtitle.Format.Font.Color = Color.Parse("#55716B");
        subtitle.Format.SpaceBefore = Unit.FromPoint(2);

        var hero = section.AddParagraph();
        hero.Format.SpaceBefore = Unit.FromCentimeter(0.8);
        hero.Format.SpaceAfter = Unit.FromCentimeter(0.6);
        hero.Format.Shading.Color = summary.HealthCheckPassed ? Color.Parse("#E8F7F2") : Color.Parse("#FFF4DF");
        hero.Format.Borders.Color = summary.HealthCheckPassed ? Color.Parse("#58B9A9") : Color.Parse("#C79A45");
        hero.Format.Borders.Width = Unit.FromPoint(0.8);
        hero.Format.LeftIndent = Unit.FromCentimeter(0.35);
        hero.Format.RightIndent = Unit.FromCentimeter(0.35);
        hero.AddFormattedText(summary.HealthCheckPassed ? "Ambiente validado e pronto para operar" : "Ambiente instalado com atenção pendente", TextFormat.Bold);
        hero.AddLineBreak();
        hero.AddText($"Referência {summary.Reference} | {summary.StartedAt:dd/MM/yyyy HH:mm zzz} | modo {summary.InstallMode}");

        AddSectionHeading(section, "Implantação");
        AddKeyValueTable(section,
            ("Produto", $"{summary.ProductName} {summary.ProductVersion}"),
            ("Instalador", summary.InstallerVersion),
            ("Diretório", summary.InstallPath),
            ("Acesso", summary.AccessUrl),
            ("Duração", FormatDuration(summary.DurationSeconds)));

        AddSectionHeading(section, "Rede e banco de dados");
        AddKeyValueTable(section,
            ("Porta do Lion", FormatPort(summary.HttpPort)),
            ("Porta do PostgreSQL", FormatPort(summary.DatabasePort)),
            ("Banco", $"{summary.Database.Name} em {summary.Database.Host}:{summary.Database.Port}"),
            ("Modo do banco", summary.Database.Mode),
            ("Usuário técnico", summary.Database.User));

        AddSectionHeading(section, "Identidades criadas");
        AddTable(section, ["Usuário", "Responsabilidade"], summary.CreatedUsers.Select(user => new[] { user.UserName, user.Role }));

        AddSectionHeading(section, "Serviços Windows");
        AddTable(section, ["Serviço", "Inicialização", "Estado"], summary.Services.Select(service => new[] { service.DisplayName, service.StartMode, service.State }));

        AddSectionHeading(section, "Ambiente");
        AddKeyValueTable(section,
            ("Computador", summary.MachineName),
            ("Sistema", summary.OperatingSystem),
            ("Arquitetura", summary.Architecture),
            ("Verificação de saúde", summary.HealthCheckPassed ? "Aprovada" : "Pendente"));

        AddSectionHeading(section, "Próximos passos");
        var guidance = section.AddParagraph();
        guidance.AddText("1. Abra o endereço de acesso e entre com o superadministrador provisionado.\n");
        guidance.AddText("2. Guarde credenciais no cofre corporativo; este documento não contém segredos.\n");
        guidance.AddText("3. Inclua o diretório de dados do PostgreSQL na política de backup.\n");
        guidance.AddText("4. Informe a referência acima ao suporte em qualquer atendimento.");

        var hash = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(summary)))).ToLowerInvariant();
        var integrity = section.AddParagraph();
        integrity.Format.SpaceBefore = Unit.FromCentimeter(0.7);
        integrity.Format.Font.Size = 7.5;
        integrity.Format.Font.Color = Color.Parse("#55716B");
        integrity.AddText($"SHA-256 do manifesto sanitizado: {hash}");
        return document;
    }

    private static void DefineStyles(Document document)
    {
        var normal = document.Styles[StyleNames.Normal]!;
        normal.Font.Name = "Segoe UI";
        normal.Font.Size = 9.5;
        normal.Font.Color = Color.Parse("#14231F");
        normal.ParagraphFormat.SpaceAfter = Unit.FromPoint(4);

        var title = document.Styles.AddStyle("SavannazTitle", StyleNames.Normal);
        title.Font.Name = "Segoe UI Semibold";
        title.Font.Size = 21;
        title.Font.Color = Color.Parse("#0A2D27");
        title.ParagraphFormat.SpaceAfter = 0;
    }

    private static void AddSectionHeading(Section section, string text)
    {
        var paragraph = section.AddParagraph(text);
        paragraph.Format.Font.Name = "Segoe UI Semibold";
        paragraph.Format.Font.Size = 12;
        paragraph.Format.Font.Color = Color.Parse("#0D6F73");
        paragraph.Format.SpaceBefore = Unit.FromCentimeter(0.55);
        paragraph.Format.SpaceAfter = Unit.FromCentimeter(0.18);
        paragraph.Format.KeepWithNext = true;
    }

    private static void AddKeyValueTable(Section section, params (string Label, string Value)[] entries)
    {
        var table = section.AddTable();
        table.Borders.Color = Color.Parse("#D7E2DE");
        table.Borders.Width = Unit.FromPoint(0.5);
        table.AddColumn(Unit.FromCentimeter(4.2));
        table.AddColumn(Unit.FromCentimeter(12.7));
        foreach (var (label, value) in entries)
        {
            var row = table.AddRow();
            row.Cells[0].Shading.Color = Color.Parse("#EFF5F2");
            row.Cells[0].AddParagraph(label).Format.Font.Bold = true;
            var valueParagraph = row.Cells[1].AddParagraph(value);
            valueParagraph.Format.Font.Size = value.Length > 90 ? 8 : 9.5;
            for (var index = 0; index < row.Cells.Count; index++)
                row.Cells[index].VerticalAlignment = VerticalAlignment.Center;
        }
    }

    private static void AddTable(Section section, string[] headers, IEnumerable<string[]> rows)
    {
        var table = section.AddTable();
        table.Borders.Color = Color.Parse("#D7E2DE");
        table.Borders.Width = Unit.FromPoint(0.5);
        var width = 16.9 / headers.Length;
        foreach (var _ in headers) table.AddColumn(Unit.FromCentimeter(width));
        var header = table.AddRow();
        header.Shading.Color = Color.Parse("#0A2D27");
        for (var index = 0; index < headers.Length; index++)
        {
            var paragraph = header.Cells[index].AddParagraph(headers[index]);
            paragraph.Format.Font.Bold = true;
            paragraph.Format.Font.Color = Colors.White;
        }
        foreach (var values in rows)
        {
            var row = table.AddRow();
            for (var index = 0; index < headers.Length; index++) row.Cells[index].AddParagraph(values[index]);
        }
    }

    private static void AddFooter(Section section, string reference)
    {
        var footer = section.Footers.Primary.AddParagraph();
        footer.Format.Font.Size = 7.5;
        footer.Format.Font.Color = Color.Parse("#55716B");
        footer.AddText($"SAVANNAZ Horizon Circuit | {reference} | página ");
        footer.AddPageField();
        footer.AddText(" de ");
        footer.AddNumPagesField();
    }

    private static void DrawBrandMark(PdfSharp.Pdf.PdfPage page)
    {
        using var graphics = XGraphics.FromPdfPage(page);
        graphics.Save();
        graphics.TranslateTransform(58, 46);
        graphics.ScaleTransform(0.68);

        var primary = new XGraphicsPath();
        primary.StartFigure();
        primary.AddBezier(39, 10, 32, 6, 22, 6, 15, 10);
        primary.AddBezier(15, 10, 8, 14, 8, 20, 14, 23);
        primary.AddBezier(14, 23, 19, 26, 28, 22, 35, 26);
        primary.AddBezier(35, 26, 42, 30, 40, 37, 33, 40);
        primary.AddBezier(33, 40, 25, 44, 15, 41, 9, 37);
        var primaryPen = new XPen(XColor.FromArgb(13, 111, 115), 4.2)
        {
            LineCap = XLineCap.Round,
            LineJoin = XLineJoin.Round,
        };
        graphics.DrawPath(primaryPen, primary);

        var signal = new XGraphicsPath();
        signal.StartFigure();
        signal.AddBezier(9, 11, 16, 17, 24, 18, 33, 14);
        signal.StartFigure();
        signal.AddBezier(15, 35, 23, 30, 32, 31, 40, 37);
        var signalPen = new XPen(XColor.FromArgb(198, 133, 40), 2)
        {
            LineCap = XLineCap.Round,
            LineJoin = XLineJoin.Round,
        };
        graphics.DrawPath(signalPen, signal);

        var core = new XGraphicsPath();
        core.AddPolygon([new XPoint(24, 20), new XPoint(28, 24), new XPoint(24, 28), new XPoint(20, 24)]);
        graphics.DrawPath(new XSolidBrush(XColor.FromArgb(32, 36, 31)), core);
        graphics.DrawEllipse(new XSolidBrush(XColor.FromArgb(198, 133, 40)), 36.6, 7.6, 4.8, 4.8);
        graphics.DrawEllipse(new XSolidBrush(XColor.FromArgb(13, 111, 115)), 6.6, 34.6, 4.8, 4.8);
        graphics.Restore();
    }

    private static string FormatPort(InstallationPortSummary port) => port.Changed
        ? $"{port.EffectivePort} (preferencial {port.PreferredPort} indisponível)"
        : port.EffectivePort.ToString();

    private static string FormatDuration(long seconds) => TimeSpan.FromSeconds(seconds).ToString(@"hh\:mm\:ss");
}
