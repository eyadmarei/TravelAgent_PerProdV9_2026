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
        return os.environ.get('COMPANY_WEBSITE', 'www.arabtravel.ps')
    
    @classmethod
    def get_company_email(cls):
        return os.environ.get('COMPANY_EMAIL', 'Info@arabtravel.ps')
    
    @classmethod
    def get_company_phone(cls):
        return os.environ.get('COMPANY_PHONE', 'Tel: +970 2 2956640 | +970 2 2953537 | Fax: +970 2 2951331 | Mob: +970 599 440441')
    
    @classmethod
    def get_company_address(cls):
        return os.environ.get('COMPANY_ADDRESS', 'رام الله – ش.الارسال – عمارة لجنة الزكاة – مقابل مجمع المعراج – بجانب الطريفي مول – ط1 | P.O.Box: 27')
    
    @classmethod
    def get_banking_info(cls):
        return os.environ.get('COMPANY_BANKING_INFO', 
            'Arab Bank: USD ACC 9070-142464-510 | IBAN: PS76 ARAB 0000 0000 9070 1424 6457 0 • '
            'Bank of Palestine: USD ACC 2220908 | IBAN: PS58 PALS 0458 2220 9080 0130 0000 0 • '
            'Al-Quds Bank (بنك القدس): ACC: 0402/8052590/002/0010/000 | IBAN: PS57 ALDN 0402 8052 5900 0200 1000 0'
        )
    
    @classmethod
    def get_corporate_email(cls):
        return os.environ.get('COMPANY_CORPORATE_EMAIL', 'Arabi@nowworld.com')
    
    @classmethod
    def get_customer_email(cls):
        return os.environ.get('COMPANY_CUSTOMER_EMAIL', 'Info@arabtravel.ps')
    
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
            'banking_info': cls.get_banking_info(),
            'corporate_email': cls.get_corporate_email(),
            'customer_email': cls.get_customer_email()
        }