import tkinter as tk
import specimen_data_class
import logging
import time

# Yes, it's shit, it's confusing, it's a mess. It works most of the time and that's good enough.

print("Data processing V1.3")
# Made flexural testing able to use crosshead displacement. Should be selected automatically.
# Added in more options to be automatically checked for flexural sample dimensions and support span.
# Asks for gauge length and area if not found automatically.
# Can now use crosshead displacement instead of extensometer for tensile and flexural tests. Automatically selected based on peak extension value. Assumes if peak elongation < 0.01 mm then extensometer is not used
# V1.3: Optional compliance correction (mm/N) for Wance flexural.

logging.basicConfig(filename="logging.log", level=logging.DEBUG, format='%(asctime)s %(name)s %(message)s')
logger = logging.getLogger(__name__)
logging.getLogger('matplotlib.font_manager').disabled = True
logging.getLogger('matplotlib.pyplot').disabled = True
logging.getLogger('PIL.PngImagePlugin').disabled = True

try:
	while 1:
		data_type = None
		sample_type = None

		while data_type != "wance" and data_type != "timegroup" and data_type != "time":
			data_type = input("Input machine type, Wance or TimeGroup: ").strip().lower()

		if data_type == 'wance':
			while sample_type != "tensile" and sample_type != "flexural":
				sample_type = input("Input sample type, tensile or flexural: ").strip().lower()
		else:
			sample_type = 'tensile'

		with specimen_data_class.test_specimen(data_type, sample_type) as sample:

			if sample_type == "tensile":
				sample.chooseMarkerPoints(20, 40)
				while(1):
					next_step = input("Do you want to find yield using different marker points, y/n?")
					next_step = next_step.strip().lower()
					if 'y' in next_step:
						sample.chooseMarkerPoints()
					elif 'n' in next_step:
						print("Finished processing sample")
						break


		next_step = input("Exit to exit or any other key to look at a new sample: ").strip().lower()

		if next_step == "exit":
			break

	print("Finished")
	time.sleep(3)

except Exception as err:
	print("Error occured, check the log file for details.")
	logger.error(err)
	time.sleep(10)