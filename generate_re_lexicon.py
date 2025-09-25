# generate_re_lexicon.py - No external dependencies version
class ReadableEnglishLexicon:
    def __init__(self):
        self.code_to_phones = self.build_phoneme_mappings()
        
    def build_phoneme_mappings(self):
        """RE code to ARPABET mappings."""
        return {
            'a1': ['AE'], 'a2': ['EY'], 'a3': ['AA'], 'a4': ['AO'],
            'e1': ['EH'], 'e2': ['IY'], 'e3': ['ER'], 'e4': ['AH'],
            'i1': ['IH'], 'i2': ['AY'], 'i3': ['IY'],
            'o1': ['AA'], 'o2': ['OW'], 'o3': ['AO'], 'o4': ['UH'],
            'u1': ['AH'], 'u2': ['UW'], 'u3': ['UH'], 'u4': ['Y', 'UW'],
            'b1': ['B'], 'c1': ['K'], 'c2': ['S'], 'ch1': ['CH'],
            'd1': ['D'], 'f1': ['F'], 'g1': ['G'], 'g2': ['JH'],
            'h1': ['HH'], 'j1': ['JH'], 'k1': ['K'], 'l1': ['L'],
            'm1': ['M'], 'n1': ['N'], 'ng1': ['NG'], 'p1': ['P'],
            'r1': ['R'], 's1': ['S'], 's2': ['Z'], 'sh1': ['SH'],
            't1': ['T'], 'th1': ['TH'], 'th2': ['DH'], 'v1': ['V'],
            'w1': ['W'], 'y1': ['Y'], 'y2': ['IY'], 'z1': ['Z'],
            '-': []
        }
    
    def generate_basic_lexicon(self):
        """Generate a basic lexicon - returns empty since Vosk has its own."""
        return {}
    
    def re_code_to_phonemes(self, re_code):
        """Convert RE code to phonemes."""
        phonemes = []
        i = 0
        
        while i < len(re_code):
            if re_code[i] == '-':
                i += 1
                continue
            elif re_code[i].isalpha():
                code = re_code[i]
                i += 1
                if i < len(re_code) and re_code[i].isdigit():
                    code += re_code[i]
                    i += 1
                
                if code in self.code_to_phones:
                    phonemes.extend(self.code_to_phones[code])
            else:
                i += 1
        
        return phonemes