# After tag_two_column_signatures.py: give signature/date tags their own tiny, raised
# runs with explicit box sizes, and add space above each By: line so the signature box
# sits between the header row and the By: line. Optionally page-break before the first
# "Signatures" heading.  Usage: finish_signature_boxes.py in.docx out.docx [--break-first]
import sys, zipfile, re
src, dst = sys.argv[1], sys.argv[2]
brk = '--break-first' in sys.argv
zin = zipfile.ZipFile(src); x = zin.read('word/document.xml').decode()

sizes = {'signature': 'width=170;height=26', 'date': 'width=120;height=13'}
raise_by = {'signature': '44', 'date': '12'}
pat = re.compile(r'<w:t(?: xml:space="preserve")?> \{\{((?:RL|Co) (?:Signature|Date));type=(signature|date);role=(RhodeLabs|Company)\}\}</w:t></w:r>')
def rep(m):
    name, typ, role = m.groups()
    rpr = f'<w:rPr><w:position w:val="{raise_by[typ]}"/><w:sz w:val="1"/><w:szCs w:val="1"/></w:rPr>'
    return '</w:r><w:r>' + rpr + '<w:t xml:space="preserve">{{' + f'{name};type={typ};role={role};{sizes[typ]}' + '}}</w:t></w:r>'
x, k = pat.subn(rep, x)
assert k % 4 == 0 and k > 0, k  # 2 signature + 2 date tags per section (RL + Co)
print('resized tags:', k)

# Space before each By: paragraph that holds a signature tag.
n = 0; start = 0
while True:
    i = x.find(';type=signature;', start)
    if i < 0: break
    p = x.rfind('<w:p ', 0, i); p2 = x.rfind('<w:p>', 0, i); p = max(p, p2)
    pe = x.find('</w:pPr>', p)
    para = x[p:pe]
    if 'w:before=' not in para and '<w:spacing ' in para:
        para2 = para.replace('<w:spacing ', '<w:spacing w:before="160" ', 1)
        x = x[:p] + para2 + x[pe:]; i += len(para2) - len(para); n += 1
    start = i + 10
print('By: paragraphs spaced:', n)

if brk:
    i = x.find('>Signatures<'); s = max(x.rfind('<w:p ', 0, i), x.rfind('<w:p>', 0, i)); pe = x.find('</w:pPr>', s)
    seg = x[s:pe]
    if 'pageBreakBefore' not in seg:
        seg2 = seg.replace('<w:pStyle w:val="Heading1"/>', '<w:pStyle w:val="Heading1"/><w:pageBreakBefore/>', 1)
        assert seg2 != seg, 'Signatures heading style not found'
        x = x[:s] + seg2 + x[pe:]; print('page break before first Signatures heading')

z = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
for it in zin.infolist(): z.writestr(it, x.encode() if it.filename == 'word/document.xml' else zin.read(it.filename))
z.close()
