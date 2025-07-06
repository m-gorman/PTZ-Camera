from collections import defaultdict, deque
import random

ALLOWED_LABELS = [
    'person',
    'car',
    'dog'
]

class DetectionSmoother:
    def __init__(self, min_frames=1, max_miss=2, history_len=5):
        self.min_frames = 5
        self.max_miss = 5
        self.history_len = history_len
        self.bbox_history = defaultdict(lambda: deque(maxlen=self.history_len))  # id: deque of bboxes
        self.miss_count = defaultdict(int)  # id: miss count
        self.label_map = {}  # id: label
        self.midpoint_history = defaultdict(lambda: deque(maxlen=10))  # id: deque of midpoints
        self.person_info = {}  # id: person info (name, age, gender, salary)
        
        # Fun data for random generation
        self.first_names = ["Alice", "Bob", "Charlie", "Diana", "Eve", "Frank", "Grace", "Henry", 
                           "Ivy", "Jack", "Kate", "Liam", "Maya", "Noah", "Olivia", "Paul", 
                           "Quinn", "Ruby", "Sam", "Tara", "Uma", "Victor", "Wendy", "Xander", 
                           "Yara", "Zoe", "Alex", "Blake", "Casey", "Drew", "Emery", "Finley"]
        self.last_names = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", 
                          "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez", 
                          "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin"]
        self.genders = ["Male", "Female", "Non-binary"]

    def generate_random_person_info(self, obj_id):
        """Generate random personal information for a detected person"""
        if obj_id not in self.person_info:
            first_name = random.choice(self.first_names)
            last_name = random.choice(self.last_names)
            age = random.randint(18, 75)
            gender = random.choice(self.genders)
            salary = random.randint(25000, 150000)
            
            self.person_info[obj_id] = {
                'name': f"{first_name} {last_name}",
                'age': age,
                'gender': gender,
                'salary': salary
            }
        return self.person_info[obj_id]

    def compute_new_bbox(bbox_history):
        return

    def update(self, detections):
        current_ids = set()
        for det in detections:
            obj_id = det.get('id', -1)
            label = det['label']
            if label not in ALLOWED_LABELS:
                continue
            bbox = det['bbox']
            current_ids.add(obj_id)
            self.bbox_history[obj_id].append(bbox)
            self.miss_count[obj_id] = 0
            self.label_map[obj_id] = label
            # Track midpoints
            x1, y1, x2, y2 = bbox
            xm = (x2 + x1) / 2
            ym = (y2 + y1) / 2
            self.midpoint_history[obj_id].append((xm, ym))

        # Update miss counts and keep sticky bboxes
        for obj_id in list(self.bbox_history.keys()):
            if obj_id not in current_ids:
                self.miss_count[obj_id] += 1
                if self.miss_count[obj_id] > self.max_miss:
                    del self.bbox_history[obj_id]
                    del self.miss_count[obj_id]
                    if obj_id in self.label_map:
                        del self.label_map[obj_id]
                    if obj_id in self.person_info:
                        del self.person_info[obj_id]

        # Return stable detections (use latest bbox)
        stable = []
        for obj_id, bboxes in self.bbox_history.items():
            if len(bboxes) >= self.min_frames:
                latest_bbox = bboxes[-1]
                x1, y1, x2, y2 = latest_bbox
                xm = (x2+x1) / 2
                ym = (y2+y1) / 2
                label = self.label_map.get(obj_id, 'sticky')
                
                # Generate fun personal info
                person_info = self.generate_random_person_info(obj_id)
                fun_label = f"{person_info['name']} ({person_info['age']}, {person_info['gender']}, ${person_info['salary']:,})" if label == 'person' else ''
                
                stable.append({
                    'label': label, 
                    'id': obj_id, 
                    'bbox': latest_bbox, 
                    'mp': (xm, ym),
                    'fun_label': fun_label,
                    'person_info': person_info
                })
        return stable
