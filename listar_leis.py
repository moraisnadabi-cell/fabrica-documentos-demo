from pathlib import Path
p = Path('legislacao/municipal')
for f in sorted(p.glob('*.txt')):
    print(f.name)
