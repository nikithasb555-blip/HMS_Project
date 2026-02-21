import requests
import json

def check_system_status():
    print("HMS System Status Check")
    print("="*50)
    
    base_url = "http://127.0.0.1:8000"
    frontend_url = "http://127.0.0.1:8080"
    
    # Check backend
    try:
        response = requests.get(f"{base_url}/", timeout=5)
        if response.status_code == 200:
            print("Backend Server: RUNNING")
            print(f"   URL: {base_url}")
        else:
            print(f"Backend Server: ERROR {response.status_code}")
    except:
        print("Backend Server: NOT RUNNING")
        print(f"   URL: {base_url}")
    
    print()
    
    # Check frontend files
    import os
    frontend_files = [
        "login.html",
        "index.html"
    ]
    
    print("Frontend Files:")
    for file in frontend_files:
        if os.path.exists(f"frontend/{file}"):
            print(f"   {file}")
        else:
            print(f"   {file}")
    
    # Check if advanced files are removed
    removed_files = [
        "dashboard.html",
        "admin-dashboard.html",
        "js/unified-dashboard.js", 
        "js/admin-dashboard.js"
    ]
    
    print("\nRemoved Advanced Files:")
    for file in removed_files:
        if not os.path.exists(f"frontend/{file}"):
            print(f"   {file} - REMOVED")
        else:
            print(f"   {file} - STILL EXISTS")
    
    print()
    
    # Check database
    try:
        import django
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'hms.settings')
        import sys
        sys.path.append(os.path.dirname(os.path.abspath(__file__)))
        sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backend'))
        django.setup()
        
        from hospital.models import Patient, Doctor, UserRole, ActivityLog
        
        patient_count = Patient.objects.count()
        doctor_count = Doctor.objects.count()
        user_role_count = UserRole.objects.count()
        activity_count = ActivityLog.objects.count()
        
        print("Database Status:")
        print(f"   Patients: {patient_count}")
        print(f"   Doctors: {doctor_count}")
        print(f"   User Roles: {user_role_count}")
        print(f"   Activity Logs: {activity_count}")
        
    except Exception as e:
        print(f"Database Error: {e}")
    
    print()
    
    print("Test Users:")
    print("   admin/password123 - ADMIN")
    print("   doctor1/password123 - DOCTOR")
    print("   nurse1/password123 - NURSE")
    print("   receptionist1/password123 - RECEPTIONIST")
    print("   pharmacist1/password123 - PHARMACIST")
    print("   patient1/password123 - PATIENT")
    
    print("="*50)
    print("System Ready for Testing!")

if __name__ == '__main__':
    check_system_status()
