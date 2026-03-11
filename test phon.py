import phonenumbers



def is_international_number(num, home_region="PK", home_cc=92):
    try:
        s = str(num).strip()

        # Reject scientific notation / junk early
        if "e" in s.lower():
            return False

        # If it has +, parse as international
        if s.startswith("+"):
            n = phonenumbers.parse(s, None)
        else:
            # No +: interpret as a number written in home region format
            n = phonenumbers.parse(s, home_region)

        if not phonenumbers.is_valid_number(n):
            return False

        # International if country calling code != Pakistan (92)
        return phonenumbers.country_code_for_number(n) != home_cc

    except Exception:
        return False
