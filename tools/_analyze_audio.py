import wave, numpy as np
p = 'data/call-sessions/2026-11-30/voice-7009fd03d9bf4e57b91eb242891c2fed/recording.wav'
w = wave.open(p, 'rb')
print('channels', w.getnchannels(), 'rate', w.getframerate(), 'width', w.getsampwidth(), 'frames', w.getnframes(), 'dur', round(w.getnframes()/w.getframerate(),2))
data = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2')
ch = w.getnchannels()
data = data.reshape(-1, ch)
for i in range(ch):
    c = data[:, i].astype(np.float64)
    print(f'ch{i}: peak={int(np.max(np.abs(c)))} rms={c.std():.0f} clipped={int(np.sum(np.abs(c)>=32700))}')
# 1-second RMS profile for each channel
sec = w.getframerate()
n = data.shape[0]//sec
for i in range(ch):
    prof = [int(data[j*sec:(j+1)*sec, i].astype(np.float64).std()) for j in range(n)]
    print(f'ch{i} rms/sec:', prof)
