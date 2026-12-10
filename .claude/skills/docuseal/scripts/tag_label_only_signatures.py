# Tag a referral agreement whose signature blocks are bare labels (By:/Name:/...)
# with no underscore lines: first block = Rhode Labs, second = Partner.
# Each tag gets its own tiny, raised run with an explicit box size, placed right
# after its label. The partner-name blank (a run of underscores before
# ("Partner")) becomes a normal tag.  Usage: in.docx out.docx
import sys, zipfile, re
src, dst = sys.argv[1], sys.argv[2]
zin = zipfile.ZipFile(src); x = zin.read('word/document.xml').decode()

m = re.search(r'_{15,} \(“Partner”\)', x); assert m, 'partner blank not found'
x = x[:m.start()] + '{{Partner Legal Name;role=Partner}} (“Partner”)' + x[m.end():]

spec = {  # label: (field suffix, type, width, height, raise in half-points)
    'By:':    ('Signature', 'signature', 170, 26, 44),
    'Name:':  ('Name', None, 150, 14, 12),
    'Title:': ('Title', None, 150, 14, 12),
    'Date:':  ('Date', 'date', 120, 13, 12),
    'Email:': ('Email', None, 150, 14, 12),
}
sig_start = x.find('>Signatures<'); assert sig_start > 0
head, tail = x[:sig_start], x[sig_start:]
count = 0
for role, prefix in (('RhodeLabs', 'RL'), ('Partner', 'Partner')):
    for lab, (suffix, typ, w, h, up) in spec.items():
        pat = re.compile(r'(<w:t xml:space="preserve">' + re.escape(lab) + r'</w:t></w:r>)')
        mm = pat.search(tail); assert mm, (role, lab)
        attrs = (f';type={typ}' if typ else '') + f';role={role};width={w};height={h}'
        run = ('<w:r><w:rPr><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr><w:t xml:space="preserve">   </w:t></w:r>'
               '<w:r><w:rPr><w:position w:val="%s"/><w:sz w:val="1"/><w:szCs w:val="1"/></w:rPr>'
               '<w:t xml:space="preserve"> {{%s %s%s}}</w:t></w:r>') % (up, prefix, suffix, attrs)
        tail = tail[:mm.end()] + run + tail[mm.end():]
        if lab == 'By:':  # room above the By: line for the signature box
            p = max(tail.rfind('<w:p ', 0, mm.start()), tail.rfind('<w:p>', 0, mm.start()))
            pe = tail.find('</w:pPr>', p); para = tail[p:pe]
            if '<w:spacing ' in para and 'w:before=' not in para:
                para2 = para.replace('<w:spacing ', '<w:spacing w:before="200" ', 1)
                tail = tail[:p] + para2 + tail[pe:]
        # move the search point past this label so the next role finds its own block
        nxt = tail.find(lab + '</w:t>', mm.start()) + len(lab)
        head, tail = head + tail[:nxt], tail[nxt:]
        count += 1
x = head + tail
# Shrink empty paragraphs after the final table, if any, to avoid a blank last page.
i = x.rfind('</w:tbl>'); e = x.find('<w:sectPr', i)
if i > 0 and '<w:t' not in x[i:e]:
    seg = re.sub(r'<w:pPr>.*?</w:pPr>', '<w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr></w:pPr>', x[i:e], flags=re.S)
    x = x[:i] + seg + x[e:]
print('signature tags placed:', count)
print(sorted(set(re.findall(r'\{\{[^}]*\}\}', x))))
z = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
for it in zin.infolist(): z.writestr(it, x.encode() if it.filename == 'word/document.xml' else zin.read(it.filename))
z.close()
