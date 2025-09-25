# # app/utils/audio_utils.py
# import numpy as np
# from scipy import signal
# import webrtcvad

# from app.config import settings

# class AudioProcessor:
#     """Audio processing utilities"""
    
#     def __init__(self):
#         self.vad = webrtcvad.Vad(2)  # Aggressiveness level 2
        
#     def bytes_to_numpy(self, audio_bytes: bytes) -> np.ndarray:
#         """Convert byte stream to numpy array"""
#         return np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    
#     def numpy_to_bytes(self, audio_array: np.ndarray) -> bytes:
#         """Convert numpy array to byte stream"""
#         return (audio_array * 32768.0).astype(np.int16).tobytes()
    
#     def detect_speech_end(self, audio: np.ndarray, silence_duration: float = 0.3) -> bool:
#         """Detect if speech has ended"""
        
#         # Convert to bytes for VAD
#         audio_bytes = self.numpy_to_bytes(audio)
        
#         # Check last N frames for speech
#         frame_duration = 30  # ms
#         frame_size = settings.sample_rate * frame_duration // 1000
        
#         silence_frames = int(silence_duration * 1000 / frame_duration)
        
#         # Check if last N frames are silence
#         num_frames = len(audio_bytes) // (frame_size * 2)
        
#         if num_frames < silence_frames:
#             return False
        
#         for i in range(num_frames - silence_frames, num_frames):
#             frame = audio_bytes[i * frame_size * 2:(i + 1) * frame_size * 2]
#             if self.vad.is_speech(frame, settings.sample_rate):
#                 return False
        
#         return True
    
#     def resample(self, audio: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
#         """Resample audio to target sample rate"""
        
#         if orig_sr == target_sr:
#             return audio
        
#         duration = len(audio) / orig_sr
#         target_length = int(duration * target_sr)
        
#         resampled = signal.resample(audio, target_length)
#         return resampled

# app/utils/audio_utils.py
import numpy as np

class AudioProcessor:
    def bytes_to_numpy(self, audio_bytes: bytes) -> np.ndarray:
        return np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    
    def detect_speech_end(self, audio: np.ndarray, silence_threshold: float = 0.01) -> bool:
        energy = np.sqrt(np.mean(audio**2))
        return energy < silence_threshold