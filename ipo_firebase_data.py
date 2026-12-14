
import os
import json
import firebase_admin

from firebase_admin import credentials, db
from dotenv import load_dotenv


load_dotenv()


def initialize_firebase():
    if not firebase_admin._apps:
        service_account_json = os.environ["FIREBASE_SERVICE_ACCOUNT_JSON"]         

        service_account_info = json.loads(service_account_json)

        credential = credentials.Certificate(service_account_info)

        firebase_admin.initialize_app(
            credential,
            {
                "databaseURL": os.environ["FIREBASE_DATABASE_URL"]
            }
        )
        print("Firebase initialized successfully.")

#  save_gmp_history("example_ipo3", "2023-10-02", 150, 20.0)
def save_gmp_history(ipo_key, date, gmp, gmp_percentage):
    initialize_firebase()

    ref = db.reference(
        f"gmp_history/{ipo_key}/{date}"
    )

    ref.set({
        "date": date,      
        "gmp": gmp,
        "gmp_percentage": gmp_percentage
    })


def get_gmp_history(ipo_key):
    initialize_firebase()

    ref = db.reference(
        f"gmp_history/{ipo_key}"
    )
    return ref.get() or {}


def get_saved_ipo_keys():
    initialize_firebase()
    return list((db.reference("gmp_history").get() or {}).keys())


def load_ipo_gmp_history(ipo_key):    
    history = get_gmp_history(ipo_key)
    # get recent top 6 records
    data = dict(sorted(history.items(), key=lambda item: item[0], reverse=True)[:6])

    #returning only gmp_percentage array 
    gmp_percentages = [ipoinfo.get("gmp_percentage") for ipoinfo in data.values()]
    return gmp_percentages


# if __name__ == "__main__":
#     save_gmp_history("example_ipo", "2023-10-02", 150.0, 0.0)
#     save_gmp_history("example_ipo3", "2023-10-02", 150.0, 20.0)

    