# Tag an advisory agreement whose signature blocks are a two-column table
# (rows alternate: Rhode Labs cell, Company cell), appearing once for the
# Agreement and once for an Addendum. Same-named tags become one DocuSeal field
# shown in both places, so each signer fills each item once.
import sys, zipfile, re

src, dst = sys.argv[1], sys.argv[2]
zin = zipfile.ZipFile(src)
x = zin.read('word/document.xml').decode()
n = 0

def sub_once(pattern, repl, flags=0):
    global x, n
    x, k = re.subn(pattern, repl, x, count=1, flags=flags)
    assert k == 1, pattern
    n += 1

# Company legal name: preamble blank, then the addendum's long blank line.
sub_once(r'_{30} \(“Company”\)', '{{Company Legal Name;role=Company}} (“Company”)')
sub_once(r'(<w:t[^>]*>)_{60}(</w:t>)', r'\1{{Company Legal Name;role=Company}}\2')

labels = [('By:', 'Signature', 'signature'), ('Name:', 'Name', None), ('Title:', 'Title', None),
          ('Date:', 'Date', 'date'), ('Email:', 'Email', None)]
# Each label occurs 4 times in document order: RL, Company (Agreement), RL, Company (Addendum).
for lab, name, typ in labels:
    for role, prefix in [('RhodeLabs', 'RL'), ('Company', 'Co'), ('RhodeLabs', 'RL'), ('Company', 'Co')]:
        tag = '{{' + f'{prefix} {name}' + (f';type={typ}' if typ else '') + f';role={role}' + '}}'
        pat = r'(<w:t[^>]*>' + re.escape(lab) + r'</w:t>(?:(?!</w:p>).)*?<w:t[^>]*>)_{28}(</w:t>)'
        sub_once(pat, lambda m, t=tag: m.group(1) + ' ' + t + m.group(2), flags=re.S)

assert '____' not in re.sub(r'<[^>]+>', '', x), 'untagged blank left'

# Shrink empty paragraphs after the final table (avoid a blank trailing page).
i = x.rfind('</w:tbl>'); end = x.find('<w:sectPr', i)
tail = x[i:end]
if '<w:t' not in tail:
    tail = re.sub(r'<w:pPr>.*?</w:pPr>', '<w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr></w:pPr>', tail, flags=re.S)
    x = x[:i] + tail + x[end:]

print('tags', n)
print(sorted(set(re.findall(r'\{\{[^}]*\}\}', x))))
zout = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
for it in zin.infolist():
    zout.writestr(it, x.encode() if it.filename == 'word/document.xml' else zin.read(it.filename))
zout.close()
