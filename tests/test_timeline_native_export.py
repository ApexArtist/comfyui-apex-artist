"""Timeline export without FFmpeg on PATH uses ComfyUI's own PyAV encoder."""
import importlib,sys,tempfile,types,unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock
import av,numpy as np,torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parents[1]))
package=types.ModuleType('apex_native_export_tests');package.__path__=[str(ROOT)];sys.modules[package.__name__]=package
timeline=importlib.import_module('apex_native_export_tests.apex_timeline')

def write_clip(path,rgb,seconds=1,fps=24,timescale=None,with_audio=False):
    with av.open(str(path),'w') as output:
        stream=output.add_stream('h264',rate=fps);stream.width=stream.height=64;stream.pix_fmt='yuv420p'
        stream.codec_context.time_base=Fraction(1,fps)
        if timescale:stream.time_base=Fraction(1,timescale)
        sound=output.add_stream('aac',rate=48000,layout='stereo') if with_audio else None
        frame=av.VideoFrame.from_ndarray(np.full((64,64,3),rgb,dtype=np.uint8),format='rgb24').reformat(format='yuv420p')
        for index in range(round(seconds*fps)):
            frame.pts,frame.time_base=index,Fraction(1,fps);output.mux(stream.encode(frame))
        output.mux(stream.encode(None))
        if sound:
            tone=av.AudioFrame.from_ndarray(np.full((2,round(48000*seconds)),.1,dtype=np.float32),format='fltp',layout='stereo')
            tone.sample_rate,tone.pts=48000,0
            for packet in av.AudioResampler(format='fltp',layout='stereo',rate=48000,frame_size=1024).resample(tone):
                output.mux(sound.encode(packet))
            output.mux(sound.encode(None))

class NativeTimelineExport(unittest.TestCase):
    def setUp(self):
        patcher=mock.patch.object(timeline,'_ffmpeg_executable',return_value=None);patcher.start();self.addCleanup(patcher.stop)

    def test_trimmed_cuts_and_song_audio_without_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=timeline.TimelineStore(root/'timelines')
            project={'project_id':'test','fps':24};store.project_dir('test').mkdir(parents=True)
            videos=[]
            for index,rgb in enumerate(((255,0,0),(0,0,255))):
                source=root/f'{index}.mp4';write_clip(source,rgb,timescale=12288 if index else None,with_audio=True)
                with av.open(str(source)) as movie:self.assertTrue(movie.streams.audio)
                videos.append(timeline.InputImpl.VideoFromFile(str(source)).as_trimmed(.25,.5))
            audio={'waveform':torch.zeros((1,2,48000)),'sample_rate':48000}
            for sound in (audio,None):
                result=timeline.assemble_timeline(videos,sound,project,store)
                self.assertIn('assembled-native-',Path(result.get_stream_source()).name)
                with av.open(result.get_stream_source()) as movie:
                    frames=list(movie.decode(video=0))
                    self.assertEqual(bool(movie.streams.audio),sound is not None)
                    if sound is not None:
                        self.assertAlmostEqual(float(movie.streams.audio[0].duration*movie.streams.audio[0].time_base),1,places=1)
                self.assertEqual(len(frames),24)
                self.assertTrue(all(abs(float(f.pts*f.time_base)-i/24)<1e-3 for i,f in enumerate(frames)))
                self.assertGreater(frames[0].to_ndarray(format='rgb24')[...,0].mean(),200)
                self.assertGreater(frames[12].to_ndarray(format='rgb24')[...,2].mean(),200)

    def test_project_named_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "assembled.mp4"
            output = root / "output"
            source.write_bytes(b"first edit")
            first = timeline.save_project_video(source, "My Project", output)
            self.assertEqual(first, output / "My Project.mp4")
            self.assertEqual(timeline.save_project_video(source, "My Project", output), first)
            source.write_bytes(b"second edit")
            second = timeline.save_project_video(source, "My Project", output)
            self.assertEqual(second, output / "My Project (2).mp4")
            self.assertEqual(first.read_bytes(), b"first edit")
            self.assertEqual(second.read_bytes(), b"second edit")
            self.assertEqual(timeline.save_project_video(source, "../CON", output).parent, output)

    def test_black_gap_clip_without_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'black.mp4';timeline.write_black_clip(path,64,48,24,.5)
            with av.open(str(path)) as movie:
                stream=movie.streams.video[0]
                self.assertAlmostEqual(float(stream.duration*stream.time_base),.5,places=3)
                frames=list(movie.decode(video=0))
            self.assertEqual(len(frames),12);self.assertLess(frames[0].to_ndarray(format='rgb24').mean(),20)

    def test_ffmpeg_only_features_say_what_needs_it(self):
        with self.assertRaisesRegex(ValueError,'needs FFmpeg for fade transitions.*Install FFmpeg on PATH'):
            timeline._ffmpeg(['-version'],'fade transitions')

if __name__=='__main__':unittest.main()
