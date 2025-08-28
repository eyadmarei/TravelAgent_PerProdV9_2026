from app import create_app

# Create Flask app using the application factory
app = create_app()

# Initialize test data if needed  
if __name__ == "__main__":
    with app.app_context():
        try:
            from app.models.user import create_test_data
            create_test_data()
        except Exception as e:
            print(f"Test data initialization: {e}")
    
    app.run(host="0.0.0.0", port=5000, debug=True)