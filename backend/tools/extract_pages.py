import sys, fitz
src, dst, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
d = fitz.open(src)
out = fitz.open()
out.insert_pdf(d, from_page=a-1, to_page=b-1)
out.save(dst)
print(f"wrote {dst} ({b-a+1} Seiten)")
