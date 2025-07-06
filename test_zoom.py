#!/usr/bin/env python3
"""
Test script to demonstrate zoom control functionality
"""

def test_zoom_logic():
    """Test the zoom logic with different scenarios"""
    
    # Simulate the zoom control parameters
    zoom_threshold_x = 50
    zoom_threshold_y = 50
    min_target_size = 0.15
    max_target_size = 0.6
    zoom_speed = 0x03
    
    def simulate_zoom_decision(dx, dy, box_w_pct, box_h_pct, current_zoom=None):
        """Simulate the zoom decision logic"""
        target_size = max(box_w_pct, box_h_pct)
        is_centered = (abs(dx) < zoom_threshold_x and abs(dy) < zoom_threshold_y)
        
        # Adaptive zoom thresholds based on current zoom level
        if current_zoom is not None:
            if current_zoom > 50:  # High zoom
                min_size = min_target_size * 0.8
                max_size = max_target_size * 1.2
            elif current_zoom > 20:  # Medium zoom
                min_size = min_target_size
                max_size = max_target_size
            else:  # Low zoom
                min_size = min_target_size * 1.2
                max_size = max_target_size * 0.8
        else:
            min_size = min_target_size
            max_size = max_target_size
        
        print(f"  Target size: {target_size:.3f}, centered: {is_centered}, zoom: {current_zoom}")
        print(f"  Min size: {min_size:.3f}, max size: {max_size:.3f}")
        
        if is_centered:
            if target_size < min_size:
                return "ZOOM IN - target too small"
            elif target_size > max_size:
                return "ZOOM OUT - target too large"
            else:
                return "ZOOM STOP - target size good"
        else:
            return "ZOOM STOP - target not centered"
    
    # Test scenarios
    scenarios = [
        # (dx, dy, box_w_pct, box_h_pct, current_zoom, description)
        (0, 0, 0.1, 0.1, 10, "Small centered target at low zoom"),
        (0, 0, 0.2, 0.2, 10, "Good sized centered target at low zoom"),
        (0, 0, 0.7, 0.7, 10, "Large centered target at low zoom"),
        (100, 100, 0.1, 0.1, 10, "Small off-center target"),
        (0, 0, 0.1, 0.1, 60, "Small centered target at high zoom"),
        (0, 0, 0.2, 0.2, 60, "Good sized centered target at high zoom"),
        (0, 0, 0.8, 0.8, 60, "Large centered target at high zoom"),
    ]
    
    print("=== ZOOM CONTROL TEST SCENARIOS ===\n")
    
    for i, (dx, dy, box_w_pct, box_h_pct, current_zoom, description) in enumerate(scenarios, 1):
        print(f"Scenario {i}: {description}")
        print(f"  Position: dx={dx}, dy={dy}")
        print(f"  Size: {box_w_pct:.3f} x {box_h_pct:.3f}")
        result = simulate_zoom_decision(dx, dy, box_w_pct, box_h_pct, current_zoom)
        print(f"  Decision: {result}")
        print()

if __name__ == "__main__":
    test_zoom_logic() 