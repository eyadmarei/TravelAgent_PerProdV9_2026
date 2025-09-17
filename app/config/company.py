"""
Company configuration settings
Reads from environment variables with sensible defaults
"""
import os

class CompanyConfig:
    """Company information configuration"""
    
    @classmethod
    def get_company_name(cls):
        return os.environ.get('COMPANY_NAME', 'Arab Office for Travel and Tourism')
    
    @classmethod
    def get_company_tagline(cls):
        return os.environ.get('COMPANY_TAGLINE', 'Travel Voucher')
    
    @classmethod
    def get_company_website(cls):
        return os.environ.get('COMPANY_WEBSITE', 'www.travelcompany.com')
    
    @classmethod
    def get_company_email(cls):
        return os.environ.get('COMPANY_EMAIL', 'info@travelcompany.com')
    
    @classmethod
    def get_company_phone(cls):
        return os.environ.get('COMPANY_PHONE', '+1-800-TRAVEL')
    
    @classmethod
    def get_company_address(cls):
        return os.environ.get('COMPANY_ADDRESS', 'Travel Street, City, Country')
    
    @classmethod
    def get_banking_info(cls):
        return os.environ.get('COMPANY_BANKING_INFO', 'Bank Details: Contact company for banking information')
    
    @classmethod
    def get_all_config(cls):
        """Get all company configuration as a dictionary"""
        return {
            'name': cls.get_company_name(),
            'tagline': cls.get_company_tagline(),
            'website': cls.get_company_website(),
            'email': cls.get_company_email(),
            'phone': cls.get_company_phone(),
            'address': cls.get_company_address(),
            'banking_info': cls.get_banking_info()
        }