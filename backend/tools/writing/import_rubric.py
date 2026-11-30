"""Import Task 1 or Task 2 tables from an official PDF supplied by the user.
Install pypdf only for this script: python -m pip install pypdf.
Full task text is retained per criterion, without fabricating band chunks.
"""
import argparse, json
from pathlib import Path
from pypdf import PdfReader

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('pdf', nargs='?', help='Local official Writing Band Descriptors PDF')
    parser.add_argument('--task', choices=('1', '2'), default='2')
    parser.add_argument('--pages', help='1-based table pages; inspect the PDF before choosing')
    parser.add_argument('--version', default='May 2023')
    parser.add_argument('--chunks-json', help='Curated JSON with one chunk per test_part × criterion × band')
    parser.add_argument('--license', required=True, help='Ghi điều khoản/giấy phép đã rà soát; không dùng giá trị phỏng đoán')
    args = parser.parse_args()
    if args.chunks_json:
        data = json.loads(Path(args.chunks_json).read_text(encoding='utf-8'))
        task_part = f'task{args.task}'
        if not isinstance(data, dict) or not isinstance(data.get('chunks'), dict) or not data.get('source_url') or not data.get('version'):
            raise SystemExit('JSON cần source_url, version và object chunks.')
        data['license'] = args.license
        if data.get('test_part') != task_part:
            raise SystemExit(f'JSON test_part phải là {task_part}.')
        seen = set()
        bands = {criterion: set() for criterion in ('TR','CC','LR','GRA')}
        for chunk_id, chunk in data['chunks'].items():
            if not isinstance(chunk, dict) or chunk.get('test_part') != task_part or chunk.get('criterion') not in ('TR','CC','LR','GRA') or not isinstance(chunk.get('text'), str) or not chunk['text'].strip():
                raise SystemExit(f'Chunk {chunk_id} thiếu test_part/criterion/text hợp lệ.')
            band = str(chunk.get('band', ''))
            if band not in tuple(str(n) for n in range(1, 10)):
                raise SystemExit(f'Chunk {chunk_id}: band phải là một giá trị từ 1 đến 9.')
            seen.add(chunk['criterion'])
            bands[chunk['criterion']].add(band)
            chunk['version'] = data['version']
        if seen != {'TR','CC','LR','GRA'}:
            raise SystemExit('JSON phải có chunk cho đủ TR, CC, LR, GRA.')
        expected_bands = {str(n) for n in range(1, 10)}
        if any(value != expected_bands for value in bands.values()):
            raise SystemExit('JSON phải có descriptor band 1–9 cho từng tiêu chí.')
        data['retrieval'] = 'metadata_filtered_local_vectors'
    else:
        if not args.pdf:
            parser.error('cần PDF hoặc --chunks-json')
        reader = PdfReader(args.pdf)
        if args.task == '1' and not args.pages:
            parser.error('--pages is required for Task 1')
        pages = [int(x) for x in (args.pages or '7,8,9').split(',')]
        text = '\n\n'.join(reader.pages[p - 1].extract_text() or '' for p in pages)
        criterion = 'Task Achievement' if args.task == '1' else 'Task Response'
        normalized = ' '.join(text.split()).casefold()
        if criterion.casefold() not in normalized or 'lexical' not in normalized or len(text) < 3000:
            raise SystemExit(f'Không nhận diện đủ bảng Task {args.task}. Kiểm tra --pages hoặc PDF.')
        # Full-table fallback is intentionally marked band=all; for true
        # criterion × band retrieval, supply reviewed chunks with --chunks-json.
        data = {'source_url': 'https://ielts.org/cdn/ielts-guides/ielts-writing-band-descriptors.pdf', 'license': args.license, 'version': args.version, 'test_part': f'task{args.task}', 'pages': pages, 'retrieval': f'full_task{args.task}_tables_per_criterion', 'chunks': {f'W{args.task}-{c}-FULL': {'test_part': f'task{args.task}', 'criterion': c, 'band': 'all', 'version': args.version, 'text': f'Assess only criterion {criterion if c == "TR" else c} using its column in these complete Task {args.task} tables:\n' + text} for c in ('TR','CC','LR','GRA')}}
    path = Path(__file__).resolve().parent / ('rubric-task1.json' if args.task == '1' else 'rubric.json')
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Đã ghi', path, '— cần kiểm tra thủ công nội dung và cột trước khi chấm thật.')

if __name__ == '__main__': main()
