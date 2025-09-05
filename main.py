from app import create_app

# Create Flask app using the application factory
app = create_app()

# Only run test data creation in development, not in production deployments
if __name__ == "__main__":
    # Only create test data if explicitly requested (not during deployment)
    import sys
    if "--init-test-data" in sys.argv:
        with app.app_context():
            try:
                from app.models.user import create_test_data
                create_test_data()
                print("Test data created successfully")
            except Exception as e:
                print(f"Test data initialization: {e}")
    
    app.run(host="0.0.0.0", port=5000, debug=True)