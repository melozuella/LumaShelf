"""Local, reversible listening DSP. No transcoding or media-file modifications."""
from array import array
import math,time
from PySide6.QtCore import QObject,QTimer,Signal
from PySide6.QtMultimedia import QAudioBufferOutput,QAudioFormat,QAudioSink,QMediaDevices,QMediaPlayer,QtAudio

MODES=[('Orijinal','original'),('Premium · dengeli','premium'),('Gece · sakin ses','night'),('8D · kulaklık','8d')]

class StereoDSP:
    def __init__(self,rate=48000,mode='premium'):
        self.rate=rate;self.mode=mode;self.low=[0.,0.];self.high=[0.,0.];self.env=0.;self.frame=0
    def process(self,data):
        samples=array('f');samples.frombytes(data)
        if self.mode=='original':return data
        if len(samples)%2:raise ValueError('Stereo PCM required')
        a=1-math.exp(-2*math.pi*180/self.rate);b=1-math.exp(-2*math.pi*2600/self.rate)
        attack=math.exp(-1/(.006*self.rate));release=math.exp(-1/(.16*self.rate));threshold=.16 if self.mode=='night' else .32;ratio=4. if self.mode=='night' else 2.2
        for i in range(0,len(samples),2):
            left=float(samples[i]);right=float(samples[i+1])
            if not math.isfinite(left):left=0.
            if not math.isfinite(right):right=0.
            pair=[left,right]
            for c in (0,1):
                x=pair[c];self.low[c]+=a*(x-self.low[c]);self.high[c]+=b*(x-self.high[c]);pair[c]=.94*x+.30*(self.high[c]-self.low[c])-.06*self.low[c]
            peak=max(abs(pair[0]),abs(pair[1]));coef=attack if peak>self.env else release;self.env=coef*self.env+(1-coef)*peak
            gain=min(1.,(threshold+max(0,self.env-threshold)/ratio)/max(self.env,1e-9))
            boost=1.15 if self.mode=='night' else 1.08
            if self.mode=='8d':
                pan=.72*math.sin(2*math.pi*self.frame/(self.rate*12));mid=(pair[0]+pair[1])*.5;side=(pair[0]-pair[1])*.25
                pair=[(mid+side)*math.sqrt(1-pan),(mid-side)*math.sqrt(1+pan)]
            for c in (0,1):
                y=pair[c]*gain*boost
                # A continuous soft knee limits peaks without wraparound/clipped integers.
                y=math.copysign(.82+.13*math.tanh((abs(y)-.82)/.13),y) if abs(y)>.82 else y
                samples[i+c]=max(-.95,min(.95,y))
            self.frame+=1
        return samples.tobytes()

class AudioEffects(QObject):
    failed=Signal(str)
    def __init__(self,player,audio,parent=None):
        super().__init__(parent);self.player=player;self.audio=audio;self.mode='original';self.sink=None;self.device=None;self.pending=bytearray();self.dsp=StereoDSP();self.received=0;self.processed=0;self.written=0;self.format=None;self.last_position=None
        fmt=QAudioFormat();fmt.setSampleRate(48000);fmt.setChannelCount(2);fmt.setSampleFormat(QAudioFormat.Float)
        self.output=QAudioBufferOutput(fmt,self);player.setAudioBufferOutput(self.output);self.output.audioBufferReceived.connect(self.accept)
        self.timer=QTimer(self);self.timer.setInterval(5);self.timer.timeout.connect(self.drain)
        player.playbackStateChanged.connect(self.state);player.playbackRateChanged.connect(self.rate_changed);player.sourceChanged.connect(lambda _:self.reset());player.positionChanged.connect(self.position)
        audio.volumeChanged.connect(self.volume);QMediaDevices(self).audioOutputsChanged.connect(self.device_changed)
    def set_mode(self,mode):
        if mode not in {v for _,v in MODES}:mode='original'
        self.reset();self.mode=mode;self.dsp=StereoDSP(mode=mode);self.audio.setMuted(False)
        if mode!='original' and abs(self.player.playbackRate()-1)>1e-6:
            self.mode='original';self.failed.emit('Ses filtreleri 1× hızda çalışır. Bu hızda Orijinal ses kullanılıyor.')
        self.player.setAudioBufferOutput(None if self.mode=='original' else self.output)
    def reset(self):
        self.timer.stop();self.pending.clear();self.last_position=None
        if self.sink:self.sink.reset();self.sink.deleteLater()
        self.sink=None;self.device=None;self.format=None;self.dsp=StereoDSP(mode=self.mode);self.audio.setMuted(False)
    def fail(self,message):
        self.mode='original';self.reset();self.player.setAudioBufferOutput(None);self.failed.emit(message+' Orijinal sese dönüldü.')
    def rate_changed(self,rate):
        if self.mode!='original' and abs(rate-1)>1e-6:self.fail('Ses filtreleri 1× hızda kullanılabilir.')
    def position(self,ms):
        if self.last_position is not None and (ms<self.last_position-100 or ms-self.last_position>650):self.reset()
        self.last_position=ms
    def device_changed(self):self.reset()
    def volume(self,value):
        if self.sink:self.sink.setVolume(value)
    def state(self,state):
        if state==QMediaPlayer.StoppedState:self.reset()
        elif self.sink:
            if state==QMediaPlayer.PausedState:self.sink.suspend();self.timer.stop()
            else:self.sink.resume();self.timer.start()
    def accept(self,buffer):
        self.received+=1
        if self.mode=='original' or not buffer.isValid() or self.player.playbackState()!=QMediaPlayer.PlayingState:return
        try:
            fmt=buffer.format()
            if fmt.sampleFormat()!=QAudioFormat.Float or fmt.channelCount()!=2:raise ValueError('Bu ses biçimi filtre tarafından desteklenmiyor.')
            start=buffer.startTime()/1000
            if start>=0 and start<self.player.position()-250:return
            if self.sink is None or self.format!=fmt:
                self.reset();self.format=fmt;self.dsp=StereoDSP(fmt.sampleRate(),self.mode);device=QMediaDevices.defaultAudioOutput()
                if device.isNull() or not device.isFormatSupported(fmt):raise ValueError('Ses aygıtı filtre çıkışını desteklemiyor.')
                self.sink=QAudioSink(device,fmt,self);self.sink.setBufferSize(fmt.bytesForDuration(80000));self.sink.setVolume(self.audio.volume());self.device=self.sink.start()
                if self.device is None or self.sink.error()!=QtAudio.NoError:raise ValueError('Ses çıkışı açılamadı.')
            raw=bytes(buffer.constData())[:buffer.byteCount()];processed=self.dsp.process(raw);self.pending.extend(processed);self.processed+=1
            if len(self.pending)>fmt.bytesForDuration(300000):raise ValueError('Ses işleme gerçek zamanın gerisinde kaldı.')
            self.audio.setMuted(True);self.drain();self.timer.start()
        except Exception as exc:self.fail(str(exc))
    def drain(self):
        if not self.sink or not self.device or self.player.playbackState()!=QMediaPlayer.PlayingState:return
        if self.sink.error() not in (QtAudio.NoError,QtAudio.UnderrunError):self.fail('Ses aygıtı bağlantısı kesildi.');return
        count=min(len(self.pending),self.sink.bytesFree())
        if count:
            written=self.device.write(bytes(self.pending[:count]))
            if written<0:self.fail('Ses tamponuna yazılamadı.');return
            del self.pending[:written];self.written+=written
