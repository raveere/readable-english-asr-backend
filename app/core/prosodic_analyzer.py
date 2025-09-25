# app/core/prosodic_analyzer.py
import numpy as np
import torch
import torch.nn as nn
from typing import List, Dict, Any, Optional
import librosa

from app.config import settings
from app.utils.logger import setup_logger

logger = setup_logger(__name__)

class SyllableDetectorLSTM(nn.Module):
    """LSTM model for syllable boundary detection"""
    
    def __init__(self, input_size=128, hidden_size=256, num_layers=2):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size,
            hidden_size,
            num_layers,
            batch_first=True,
            bidirectional=True
        )
        self.fc = nn.Linear(hidden_size * 2, 2)
        
    def forward(self, x):
        lstm_out, _ = self.lstm(x)
        out = self.fc(lstm_out)
        return torch.softmax(out, dim=-1)

class ProsodicFeatures:
    """Container for prosodic analysis results"""
    
    def __init__(self):
        self.pitch_contour = []
        self.energy_contour = []
        self.syllable_boundaries = []
        self.stress_markers = []
        
class ProsodicAnalyzer:
    """Analyze prosodic features for syllable and stress detection"""
    
    def __init__(self):
        self.syllable_model = None
        self._load_models()
        
    def _load_models(self):
        """Load pre-trained prosodic models"""
        self.syllable_model = SyllableDetectorLSTM()
        model_path = settings.model_dir / "syllable_lstm.pt"
        
        if model_path.exists():
            state_dict = torch.load(model_path, map_location='cpu')
            self.syllable_model.load_state_dict(state_dict)
            self.syllable_model.eval()
        else:
            logger.warning("Syllable model not found, using rule-based detection")
    
    async def analyze(self, audio: np.ndarray) -> ProsodicFeatures:
        """Basic prosodic analysis for single words"""
        
        features = ProsodicFeatures()
        features.pitch_contour = self._extract_pitch(audio)
        features.energy_contour = self._extract_energy(audio)
        features.syllable_boundaries = self._detect_syllables(
            audio,
            features.energy_contour
        )
        
        return features
    
    async def analyze_sentence(
        self,
        audio: np.ndarray,
        word_boundaries: List[tuple]
    ) -> ProsodicFeatures:
        """Prosodic analysis with word boundary constraints"""
        
        features = ProsodicFeatures()
        features.pitch_contour = self._extract_pitch(audio)
        features.energy_contour = self._extract_energy(audio)
        
        all_syllables = []
        for word, start_time, end_time in word_boundaries:
            start_sample = int(start_time * settings.sample_rate)
            end_sample = int(end_time * settings.sample_rate)
            
            word_audio = audio[start_sample:end_sample]
            word_syllables = self._detect_syllables(word_audio, None)
            
            for syll in word_syllables:
                syll['time'] += start_time
                all_syllables.append(syll)
        
        features.syllable_boundaries = all_syllables
        features.stress_markers = self._detect_stress(
            features.pitch_contour,
            features.energy_contour,
            word_boundaries
        )
        
        return features
    
    async def analyze_paragraph(
        self,
        audio: np.ndarray,
        word_boundaries: List[tuple],
        paragraph_context: bool = True
    ) -> ProsodicFeatures:
        """Extended prosodic analysis for paragraphs"""
        
        features = ProsodicFeatures()
        features.pitch_contour = self._extract_pitch(audio, paragraph_mode=True)
        features.energy_contour = self._extract_energy(audio)
        
        if paragraph_context:
            phrase_boundaries = self._detect_phrase_boundaries(
                features.pitch_contour,
                features.energy_contour
            )
            
            all_syllables = []
            for phrase_start, phrase_end in phrase_boundaries:
                phrase_audio = audio[
                    int(phrase_start * settings.sample_rate):
                    int(phrase_end * settings.sample_rate)
                ]
                
                phrase_syllables = self._detect_syllables(phrase_audio, None)
                for syll in phrase_syllables:
                    syll['time'] += phrase_start
                    all_syllables.append(syll)
            
            features.syllable_boundaries = all_syllables
        else:
            features.syllable_boundaries = self._detect_syllables(
                audio,
                features.energy_contour
            )
        
        features.stress_markers = self._detect_paragraph_stress(
            features.pitch_contour,
            features.energy_contour,
            word_boundaries
        )
        
        return features
    
    def _extract_pitch(
        self,
        audio: np.ndarray,
        paragraph_mode: bool = False
    ) -> List[float]:
        """Extract pitch contour using librosa"""
        
        pitches, magnitudes = librosa.piptrack(
            y=audio,
            sr=settings.sample_rate,
            hop_length=160 if not paragraph_mode else 320
        )
        
        pitch_contour = []
        for t in range(pitches.shape[1]):
            index = magnitudes[:, t].argmax()
            pitch = pitches[index, t]
            pitch_contour.append(float(pitch))
        
        return pitch_contour
    
    def _extract_energy(self, audio: np.ndarray) -> List[float]:
        """Extract energy envelope"""
        
        hop_length = 160
        frame_length = 320
        
        energy = []
        for i in range(0, len(audio) - frame_length, hop_length):
            frame = audio[i:i + frame_length]
            frame_energy = np.sqrt(np.mean(frame**2))
            energy.append(float(frame_energy))
        
        if len(energy) > 5:
            from scipy.ndimage import gaussian_filter1d
            energy = gaussian_filter1d(energy, sigma=2).tolist()
        
        return energy
    
    def _detect_syllables(
        self,
        audio: np.ndarray,
        energy: Optional[List[float]] = None
    ) -> List[Dict[str, Any]]:
        """Detect syllable boundaries"""
        
        if self.syllable_model is not None and False:  # Disabled for now
            return self._neural_syllable_detection(audio)
        else:
            return self._rule_based_syllable_detection(audio, energy)
    
    def _neural_syllable_detection(self, audio: np.ndarray) -> List[Dict[str, Any]]:
        """Use LSTM model for syllable detection"""
        
        mfcc = librosa.feature.mfcc(
            y=audio,
            sr=settings.sample_rate,
            n_mfcc=13,
            hop_length=160
        )
        
        delta = librosa.feature.delta(mfcc)
        features = np.vstack([mfcc, delta]).T
        
        features_tensor = torch.FloatTensor(features).unsqueeze(0)
        
        with torch.no_grad():
            predictions = self.syllable_model(features_tensor)
            boundaries = predictions[0, :, 1].numpy()
        
        from scipy.signal import find_peaks
        peaks, properties = find_peaks(boundaries, height=0.5, distance=10)
        
        syllables = []
        for peak_idx in peaks:
            time = peak_idx * 0.01
            confidence = float(boundaries[peak_idx])
            
            syllables.append({
                'position': 0,
                'time': time,
                'confidence': confidence
            })
        
        return syllables
    
    def _rule_based_syllable_detection(
        self,
        audio: np.ndarray,
        energy: Optional[List[float]] = None
    ) -> List[Dict[str, Any]]:
        """Rule-based syllable detection using energy dips"""
        
        if energy is None:
            energy = self._extract_energy(audio)
        
        if len(energy) < 3:
            return []
        
        from scipy.signal import find_peaks
        
        inverted_energy = [-e for e in energy]
        minima, _ = find_peaks(inverted_energy, distance=10)
        
        syllables = []
        for min_idx in minima:
            time = min_idx * 0.01
            
            if min_idx > 0 and min_idx < len(energy) - 1:
                dip_depth = (energy[min_idx-1] + energy[min_idx+1]) / 2 - energy[min_idx]
                confidence = min(1.0, dip_depth * 10)
            else:
                confidence = 0.5
            
            syllables.append({
                'position': 0,
                'time': time,
                'confidence': float(confidence)
            })
        
        return syllables
    
    def _detect_stress(
        self,
        pitch: List[float],
        energy: List[float],
        word_boundaries: List[tuple]
    ) -> List[Dict[str, Any]]:
        """Detect stress patterns in words"""
        
        stress_markers = []
        
        for word, start_time, end_time in word_boundaries:
            start_frame = int(start_time * 100)
            end_frame = int(end_time * 100)
            
            if start_frame >= len(pitch) or end_frame > len(pitch):
                continue
            
            word_pitch = pitch[start_frame:end_frame]
            word_energy = energy[start_frame:end_frame] if start_frame < len(energy) else []
            
            if len(word_pitch) > 0 and len(word_energy) > 0:
                peak_frame = np.argmax(word_energy)
                peak_time = start_time + peak_frame * 0.01
                
                avg_energy = np.mean(word_energy)
                peak_energy = word_energy[peak_frame]
                stress_strength = (peak_energy - avg_energy) / (avg_energy + 1e-6)
                
                stress_markers.append({
                    'word': word,
                    'time': peak_time,
                    'type': 'primary' if stress_strength > 0.5 else 'secondary',
                    'confidence': min(1.0, stress_strength)
                })
        
        return stress_markers
    
    def _detect_phrase_boundaries(
        self,
        pitch: List[float],
        energy: List[float]
    ) -> List[tuple]:
        """Detect phrase boundaries for paragraph processing"""
        
        boundaries = []
        
        silence_threshold = np.percentile(energy, 10) if energy else 0.01
        min_phrase_length = 50
        
        in_phrase = False
        phrase_start = 0
        
        for i, e in enumerate(energy):
            if not in_phrase and e > silence_threshold:
                in_phrase = True
                phrase_start = i
            elif in_phrase and e <= silence_threshold:
                if i - phrase_start >= min_phrase_length:
                    boundaries.append((phrase_start * 0.01, i * 0.01))
                in_phrase = False
        
        if in_phrase and len(energy) - phrase_start >= min_phrase_length:
            boundaries.append((phrase_start * 0.01, len(energy) * 0.01))
        
        return boundaries
    
    def _detect_paragraph_stress(
        self,
        pitch: List[float],
        energy: List[float],
        word_boundaries: List[tuple]
    ) -> List[Dict[str, Any]]:
        """Detect paragraph-level stress patterns"""
        
        all_stress = self._detect_stress(pitch, energy, word_boundaries)
        
        if all_stress:
            stress_values = [s['confidence'] for s in all_stress]
            prominence_threshold = np.percentile(stress_values, 75) if stress_values else 0.5
            
            for stress in all_stress:
                if stress['confidence'] >= prominence_threshold:
                    stress['paragraph_prominence'] = True
        
        return all_stress