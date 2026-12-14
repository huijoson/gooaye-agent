#!/usr/bin/env python3
"""Transcribe local episode audio with Whisper; retain timed ASR evidence.

Engines: mlx-whisper (Apple silicon, default) or faster-whisper (CPU, same
large-v3-turbo weights in CTranslate2 format). Requires the chosen engine and
ffmpeg. Does not publish or import snapshots.
"""
import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

INITIAL_PROMPT = '以下是台灣 Podcast 股癌的繁體中文逐字稿，包含投資與生活話題。'
DEFAULT_MODELS = {
    'mlx-whisper': 'mlx-community/whisper-large-v3-turbo',
    'faster-whisper': 'mobiuslabsgmbh/faster-whisper-large-v3-turbo',
}


def transcribe_mlx(audio, model_path):
    import mlx_whisper
    return mlx_whisper.transcribe(
        str(audio), path_or_hf_repo=model_path, language='zh', task='transcribe',
        verbose=None, temperature=0.0, condition_on_previous_text=False,
        initial_prompt=INITIAL_PROMPT,
    )


def decode_with_ffmpeg(audio):
    """16 kHz mono float32 PCM via the ffmpeg CLI (avoids PyAV version drift)."""
    import numpy
    pcm = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-i', str(audio),
        '-f', 's16le', '-ac', '1', '-ar', '16000', '-',
    ])
    return numpy.frombuffer(pcm, numpy.int16).astype(numpy.float32) / 32768.0


def transcribe_faster(audio, model, threads):
    segments, info = model.transcribe(
        decode_with_ffmpeg(audio), language='zh', task='transcribe', beam_size=1,
        temperature=0.0, condition_on_previous_text=False,
        initial_prompt=INITIAL_PROMPT, vad_filter=False,
    )
    rows = []
    for index, segment in enumerate(segments):
        rows.append({
            'id': index, 'seek': segment.seek, 'start': round(segment.start, 3),
            'end': round(segment.end, 3), 'text': segment.text,
            'tokens': list(segment.tokens), 'temperature': segment.temperature,
            'avg_logprob': segment.avg_logprob,
            'compression_ratio': segment.compression_ratio,
            'no_speech_prob': segment.no_speech_prob,
        })
        if index % 200 == 0:
            print(f'  {audio.stem}: {segment.end:.0f}s', flush=True)
    return {'text': ''.join(row['text'] for row in rows), 'segments': rows,
            'language': info.language}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio', type=Path, nargs='+')
    parser.add_argument('--engine', choices=sorted(DEFAULT_MODELS), default='mlx-whisper')
    parser.add_argument('--model', help='Hugging Face repo; defaults per engine')
    parser.add_argument('--revision', help='Pinned model commit (default: cached main)')
    parser.add_argument('--threads', type=int, default=0, help='faster-whisper CPU threads (0 = auto)')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    model_id = args.model or DEFAULT_MODELS[args.engine]
    from huggingface_hub import snapshot_download
    model_path = snapshot_download(model_id, revision=args.revision, local_files_only=True)
    if args.engine == 'faster-whisper':
        from faster_whisper import WhisperModel
        model = WhisperModel(model_path, device='cpu', compute_type='int8',
                             cpu_threads=args.threads)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for audio in args.audio:
        destination = args.output_dir / (audio.stem + '.json')
        digest = hashlib.sha256(audio.read_bytes()).hexdigest()
        if destination.exists():
            prior = json.loads(destination.read_text())
            if prior['audio_sha256'] != digest or prior['model'] != model_id:
                raise ValueError(f'Existing ASR evidence conflicts: {destination}')
            print(f'{audio.stem}: verified existing ASR result', flush=True)
            continue
        duration = float(subprocess.check_output([
            'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1', str(audio),
        ]))
        print(f'{audio.stem}: transcribing {duration:.1f} seconds', flush=True)
        if args.engine == 'faster-whisper':
            result = transcribe_faster(audio, model, args.threads)
        else:
            result = transcribe_mlx(audio, model_path)
        if not result['segments'] or len(result['text'].encode()) < 1000:
            raise ValueError(f'Incomplete ASR output: {audio}')
        result.update(engine=args.engine, model=model_id,
                      model_revision=Path(model_path).name, audio_sha256=digest,
                      audio_duration_seconds=duration,
                      transcribed_at=datetime.now(timezone.utc).isoformat(),
                      review_status='machine_transcribed_not_manually_verified')
        temporary = destination.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
        temporary.rename(destination)
        print(f'{audio.stem}: saved {len(result["segments"])} segments to {destination}', flush=True)


if __name__ == '__main__':
    main()
