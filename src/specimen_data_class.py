from ast import parse
from http.client import NETWORK_AUTHENTICATION_REQUIRED
from importlib.util import spec_from_file_location
import tkinter as tk
from tkinter import filedialog
import matplotlib.pyplot as plt
from pathlib import Path

# This is all awful, but it works

class test_specimen:

	# Last compliance value entered. Persists acsross tests/.db files until script closed.
	last_compliance = None

	def __init__(self, machine, test_type, max_extend_value=2):
		# This is the maximum percentage strain to be added in the x-axis of the graph
		# Having the whole test graphed is not helpful for just finding the yield point
		self.test_type = test_type.lower().strip()
		machine = machine.lower().strip()

		self.window = tk.Tk()
		self.window.wm_attributes('-topmost', 1)
		self.window.withdraw()

		if self.test_type == "tensile":
			self.max_extend_value = max_extend_value

			if machine == "timegroup" or machine == "time":
				self.__getDatasetTimeGroup()
				print("Peak load of {:.2f} kN or {:.1f} MPa.".format(self.peak_load/1000, self.uts))
			elif machine == "wance":
				self.__getTensileDatasetWance()
				print("Peak load of {:.2f} kN or {:.1f} MPa, maximum measured elongation of {:.1f} %".format(self.peak_load/1000, self.uts, self.peak_elongation))
			else:
				print("Not a valid machine type")
				return

			print("Sample area of {:.1f} mm^2 and gauge length of {:.1f} mm".format(self.area, self.gauge_length))
			self.__plotBaseline()
		
		elif (self.test_type == "flexural" and machine == "wance"):
			self.__getFlexuralDatasetWance()
		else:
			print("Not a valid test type and machine combination")
			return

	def __enter__(self):
		return self

	def __exit__(self, exc_type, exc_value, tb):
		plt.close()
		return
	
	def __getDatasetTimeGroup(self):
		dataset = []
		sample_area = 0
		gauge_length = 0
		peak_load = 0

		with  filedialog.askopenfile(parent=self.window, filetypes=[("Text", ".txt")], title="Select tensile test data file") as file:

			# file_name = "/".join(file.name.split('/')[-2:])
			# Find out the area, gauge, client, and job number
			reading_header = True

			while(reading_header):
				temp_line = file.readline()

				if ("Area" in temp_line):
					# Area is output in mm^2
					sample_area = float(temp_line.split("	")[1].strip())

				if ("GaugeLength" in temp_line):
					gauge_length = float(temp_line.split("	")[1].strip())

				if (sample_area and gauge_length):
					# Got the data we need
					# Now just clear out to the end of the header
					while(1):
						temp_line = file.readline()
						if ("index" in temp_line):
							reading_header = False
							break

			last_index = -1

			while(1):
				temp_line = file.readline().strip()
				line_data = temp_line.split("	")
				try:
					line_data = [ float(x) for x in line_data]
					if (int(line_data[0]) - last_index == 1):
						load = float(line_data[1])*1000
						parsed_data = (int(line_data[0]), load, load/sample_area, (line_data[2]/gauge_length)*100)
						if (parsed_data[3] <= self.max_extend_value):
							# Read up to 2% strain and then stop
							dataset.append(parsed_data)
						
						if load > peak_load:
							peak_load = load
						
						last_index = last_index + 1
					else:	
						break
				except ValueError:
					break
		
		self.dataset = dataset
		self.area = sample_area
		self.gauge_length = gauge_length
		self.peak_load = peak_load
		self.uts = peak_load/sample_area
		return 

	def __getTensileDatasetWance(self):
		import pyodbc

		with  filedialog.askopenfile(filetypes=[("Microsoft Access", ".mdb")], title="Select tensile test data file") as file:

			db_connection_string = 'Driver={Microsoft Access Driver (*.mdb, *.accdb)}; DBQ=' + file.name + ';'
			db_connection = pyodbc.connect(db_connection_string)
			db_cursor = db_connection.cursor()

			# Get the peak load early as it is used to auto detect the machine used
			self.detection_load = float(db_cursor.execute('SELECT MAX(LoadValue) FROM OriginalData').fetchall()[0][0])

			test_IDs = db_cursor.execute('SELECT DISTINCT TestNo FROM OriginalData').fetchall()

			selected_test_number = 0
			if len(test_IDs) != 1:
				print("Available test numbers are:")
				possible_test_numbers = []
				for test_number in test_IDs:
					print(test_number[0])
					possible_test_numbers.append(int(test_number[0]))
			

				while(1):
					try:	selected_test_number = int(input("Select test number to open: "))
					except Exception: None
					if selected_test_number not in possible_test_numbers:
						print("Not a valid test number")
					else:
						break

			else:
				selected_test_number = int(test_IDs[0][0])

			test_details = dict(self.__getWanceTestDetails(selected_test_number))

			gauge_length_found = False
			try: 
				gauge_length = float(test_details["Gauge length"])
				if gauge_length == 0:
					raise Exception("Gauge length cannot be zero")
				gauge_length_found = True
			except Exception: 
				try:
					gauge_length = float(test_details["Extensometer gauge length"])
					if gauge_length == 0:
						raise Exception("Gauge length cannot be zero")
					gauge_length_found = True
				except Exception:
					print("Gauge length not detected, it will need to be manually selected")

			if not gauge_length_found:
				gauge_length = float(input("Input gauge length: "))

			area_found = False
			try:
				area = 3.141 * (float(test_details["Original diameter"])/2)**2
				if area == 0:
					raise Exception
				area_found = True
			except Exception:
				try:
					area = float(test_details["Thickness of specimen"]) * float(test_details["Width of specimen"])
					area_found = True
				except Exception:
					try:
						area = float(test_details["Original thickness"]) * float(test_details["Original width"])
						area_found = True
					except Exception:
						print("Area not found, it will need to be selected manually")
						area = float(input("Area in mm^2: "))

			max_extend_value = (self.max_extend_value / 100) * gauge_length
			peak_load = float(db_cursor.execute('SELECT MAX(LoadValue) FROM OriginalData where TestNo={:}'.format(selected_test_number)).fetchall()[0][0])
			peak_elongation = (float(db_cursor.execute('SELECT MAX(ExtendValue) FROM OriginalData where TestNo={:g}'.format(selected_test_number)).fetchall()[0][0]) / gauge_length) * 100
			
			if abs(peak_elongation) <= 0.01:
				peak_elongation = 0
				initial_dataset = db_cursor.execute('SELECT ID, LoadValue, PositionValue FROM OriginalData WHERE TestNo={:g} ORDER BY ID'.format(selected_test_number, max_extend_value)).fetchall()
				print("Crosshead displacement used in place of extensometer data.")
			else:
				initial_dataset = db_cursor.execute('SELECT ID, LoadValue, ExtendValue FROM OriginalData WHERE TestNo={:g} AND ExtendValue<={:.4f} ORDER BY ID'.format(selected_test_number, max_extend_value)).fetchall()


	

			dataset = []
			index = 0
			for datapoint in initial_dataset:
				load = float(datapoint[1])
				dataset.append((index, load, load/area, (float(datapoint[2])/gauge_length)*100))
				index = index + 1
			
			self.peak_elongation = peak_elongation
			self.peak_load = peak_load
			self.dataset = dataset
			self.area = area
			self.gauge_length = gauge_length
			self.uts = peak_load/area

	def __getFlexuralDatasetWance(self):
		import pyodbc

		with  filedialog.askopenfile(filetypes=[("Microsoft Access", ".mdb")], title="Select tensile test data file") as file:

			db_connection_string = 'Driver={Microsoft Access Driver (*.mdb, *.accdb)}; DBQ=' + file.name + ';'
			db_connection = pyodbc.connect(db_connection_string)
			db_cursor = db_connection.cursor()

			# Get the peak load of the entire data file as it is used to auto detect the machine used
			self.detection_load = float(db_cursor.execute('SELECT MAX(LoadValue) FROM OriginalData').fetchall()[0][0])

			test_IDs = db_cursor.execute('SELECT DISTINCT TestNo FROM OriginalData').fetchall()

			selected_test_number = 0
			if len(test_IDs) != 1:
				print("Available test numbers are:")
				possible_test_numbers = []
				for test_number in test_IDs:
					print(test_number[0])
					possible_test_numbers.append(int(test_number[0]))

				while(1):
					try:
						selected_test_number = input("Select test number to open or type all to do all tests: ")
						if selected_test_number.lower() == "all":
							break
						else:
							selected_test_number = int(selected_test_number)
					except Exception: None
					if selected_test_number not in possible_test_numbers:
						print("Not a valid test number")
					else:
						break
			else:
				selected_test_number = int(test_IDs[0][0])

			if selected_test_number == "all":
				for test_number in possible_test_numbers:
					self.__processFlexuralTest(db_cursor, test_number)
			else:
				self.__processFlexuralTest(db_cursor, selected_test_number)

	def __processFlexuralTest(self, db_cursor, test_number):
		# Loads and processes a single flexural test from an open Wance data file
		self.test_ID = test_number
		test_details = dict(self.__getWanceTestDetails(test_number))

		try:
			self.span = float(test_details["Span between specimen supports"])
		except:
			try:
				self.span = float(test_details["Support span"])
			except:
				self.span = float(input("Support span [mm]: "))

		try:
			self.thickness = float(test_details["Thickness of specimen"])
		except:
			try:
				self.thickness = float(test_details["Sample thickness"])
			except:
				self.thickness = float(input("Sample thickness [mm]: "))

		try:
			self.width = float(test_details["Width of specimen"])
		except:
			try:
				self.width = float(test_details["Sample width"])
			except:
				self.width = float(input("Sample width [mm]: "))

		self.peak_load = float(db_cursor.execute('SELECT MAX(LoadValue) FROM OriginalData where TestNo={:}'.format(test_number)).fetchall()[0][0])

		# Control step one is inital loading with indicator, 2 is unloading, 3 is a load hold for indicator to be removed, and 4 is load to failure 
		# Test procedure is as described in ISO 178 and is method B
		raw_dataset = db_cursor.execute('SELECT ID, LoadValue, ExtendValue FROM OriginalData WHERE TestNo={:g} AND CtrlStep=1 ORDER BY ID'.format(test_number)).fetchall()
		if max([x[2] for x in raw_dataset]) <= 0.01 :
			# If the machine has been run without a dial indicator, only using crosshead for displacement, then it will have all zeros under extend step.
			# In that case grab the crosshead displacement from PositionValue to use instead.
			raw_dataset = db_cursor.execute('SELECT ID, LoadValue, PositionValue FROM OriginalData WHERE TestNo={:g} AND CtrlStep=1 ORDER BY ID'.format(test_number)).fetchall()
			print("Crosshead displacement used in place of indicator data.")
			# If compliance value is known/needed, entered here
			self.compliance = self.__askCompliance()
			compliance = self.compliance
		else:
			# No compliance correction if indicator data exists
			compliance = 0.0

		# Compliance correction: remove the machine deflection (compliance [mm/N] * load [N]) from each displacement
		self.dataset = [(x[0], float(x[1]), float(x[2]) - compliance * float(x[1])) for x in raw_dataset]

		self.__flexuralProcessing()

	def __askCompliance(self, label=""):
		# Optional machine compliance in mm/N.
		# Previous value kept on the class so it carries over between tests and data files.
		previous = test_specimen.last_compliance
		if previous is None:
			hint = "leave blank or 0 for none"
		else:
			hint = "leave blank to reuse {:g}, 0 for none".format(previous)

		while(1):
			compliance = input("Compliance correction [mm/N] ({}): ".format(hint)).strip()
			if compliance == "":
				compliance = 0.0 if previous is None else previous
			else:
				try:
					compliance = float(compliance)
				except ValueError:
					print("Not a valid number")
					continue
				if compliance < 0:
					print("Compliance cannot be negative")
					continue

			if compliance:
				print("Compliance correction of {:g} mm/N will be applied.".format(compliance))
			else:
				print("No compliance correction applied.")
			test_specimen.last_compliance = compliance
			return compliance

	def __getWanceTestDetails(self, test_number):
		# Returns a dict of all the test details
		import pyodbc

		# Detects which machine is being used by looking at the peak load. There should never be a test run on the 1000kN that doesn't exceed 5kN.
		if self.detection_load <= 5020:
			results_db_location = r"../Wance DB files/Wance5kN.mdb"
		else:
			results_db_location = r"../Wance DB files/Wance1000kN.mdb"

		if not Path(results_db_location).exists():
			manual_select_results_db = input("No results database file found. Do you want to manually select the results file? y/n.").strip().lower()
			if manual_select_results_db == "y" or manual_select_results_db == "yes":
				results_db_location = filedialog.askopenfilename(filetypes=[("Microsoft Access", ".mdb")], title="Select tensile test data file")
			else:
				return {}
		else:
			try:
				results_db_connection_string = 'Driver={Microsoft Access Driver (*.mdb, *.accdb)}; DBQ=' + results_db_location + ';'
				results_db_connection = pyodbc.connect(results_db_connection_string)
				results_db = results_db_connection.cursor()
				test_details = results_db.execute("SELECT Name, TheValue FROM ParamFactValue WHERE TestNo={}".format(test_number)).fetchall()
			
				return dict(test_details)
			except Exception:
				print("Results database file connection error.")
				return {}
				
		print("No results database file selected. Manual entry of parameters")
		return {}

	def chooseMarkerPoints(self, lower_percent=0, upper_percent=0):
		
		if upper_percent == 0:
			print("Input marker point values as % of {:.1f} MPa UTS.".format(self.uts))
			lower_percent = int(input("Lower percent: "))
		
		lower_mpa = lower_percent * self.uts / 100
		upper_mpa = upper_percent * self.uts / 100
		# Not sure what the goal was here but it doesn't make sense to me.
		# if upper_percent == 0 or upper_mpa >= self.dataset[-1][2]:

		#	if upper_mpa >= self.dataset[-1][2]:
		#		print("Upper percentage is too high, try again.")

		#	while(1):
		#		upper_percent = int(input("Upper percent: "))
		#		upper_mpa = upper_percent * self.uts / 100
		#		if upper_mpa >= self.dataset[-1][2] or upper_percent <= lower_percent:
		#			print("Upper percentage is too high, try again.")
		#		else:
		#			break

		below_lower_yield = True

		for data in self.dataset:
			if (below_lower_yield):
				if (data[2] >= lower_mpa):
					below_lower_yield = False
					marker_lower = data

			else:
				if (data[2] >= upper_mpa):
					marker_upper = data
					break

		# This puts the coordinates into marker_vals in the form [(low_x, high_x), (low_y, high_y)]
		self.marker_vals = [(marker_lower[3], marker_upper[3]), (marker_lower[2], marker_upper[2])]
		# (Diff y over (diff x /100))/1000 divided by 100 for percentage conversion and 1000 to go to GPa = Youngs [GPa] 
		self.youngs_modulus = ((self.marker_vals[1][1]-self.marker_vals[1][0]) / (self.marker_vals[0][1]-self.marker_vals[0][0]))/10
		
		self.__plotMarkerPoints()
		self.__findOffsetIntercept()
		return

	def __plotBaseline(self):
		
		figure, self.plot_manager = plt.subplots()
		self.plot_manager.set(xlabel="Strain [%]", ylabel="Stress [MPa]")
		plt.ion()

		x_values = list(zip(*self.dataset))[3]
		y_values = list(zip(*self.dataset))[2]

		self.plot_manager.plot(x_values, y_values)
		self.plot_manager.grid()
		plt.show()
		return

	def __plotMarkerPoints(self):
		marker_line_label = 'marker_line'
		for each_line in self.plot_manager.lines:
			if each_line._label == marker_line_label:
				each_line.remove()

		self.plot_manager.plot(self.marker_vals[0], self.marker_vals[1], color="r", zorder=5, linestyle="--", marker='x', label=marker_line_label)
		plt.show()

		return

	def __findOffsetIntercept(self):

		line_m = self.youngs_modulus * 10 
		# c = y - mx, doesnt matter what marker point is used for x and y
		line_c = self.marker_vals[1][0] - (line_m * self.marker_vals[0][0])

		# Now offset by 0.2% strain
		line_c = line_c - 0.2 * line_m
		
		# The equation of the offset line has been found, now find the intercept with the stress/strain curve
		# This is a very inefficient search, it just counts through dataset points until they cross the intercept
		# Considering the size of the files this shouldn't be too much of a problem
		index = 0
		data_length = len(self.dataset)
		while(1):
			intercept_search_x_val = self.dataset[index][3]
			intercept_search_y_val = line_m * intercept_search_x_val + line_c
			if intercept_search_y_val > self.dataset[index][2]:
				# Go back one point
				x_intercept = self.dataset[index][3]
				y_intercept = self.dataset[index][2]
				break
			elif index == data_length:
				print("Intercept not able to be found, serach has exceeded datafile length.")
				print("Try again with a different marker points or restart with a higher max extend value.")
				return
				
			else:
				index = index + 1

		self.__plotOffsetIntercept(x_intercept, y_intercept, line_m, line_c)
		print("0.2% offset yield found at {:.1f} kN, {:.1f} MPa and {:.2f}% strain with youngs modulus of {:.2f} GPa".format((y_intercept*self.area/1000), y_intercept, x_intercept, self.youngs_modulus))
		return

	def __plotOffsetIntercept(self, x_intercept, y_intercept, line_m, line_c):

		offset_line_y = [0, y_intercept*1.1]
		offset_line_x = [(y-line_c)/line_m for y in offset_line_y]

		offset_line_label = "offset_line"
		for each_line in self.plot_manager.lines:
			if each_line._label ==  offset_line_label:
				each_line.remove()
			
		self.plot_manager.plot(offset_line_x, offset_line_y, color="g", zorder=5, linestyle="-", label='offset_line')

		yield_point_label = "yield_point"
		for each_line in self.plot_manager.lines:
			if each_line._label ==  yield_point_label:
				each_line.remove()

		self.plot_manager.plot(x_intercept, y_intercept, color="k", zorder=10, marker='x', markersize=10, markeredgewidth=3, label=yield_point_label)

		return

	def __flexuralProcessing(self):
		# Flexure is much more simple than tensile and doesn't need to have markers plotted or anything like that
		# This is to get the flexural modulus and ultimate flexural strength. Process is also described in ISO 178, section 9
		e_f1 = 0.0005
		e_f2 = 0.0025

		s_1 = (e_f1 * self.span ** 2) / (6 * self.thickness)
		s_2 = (e_f2 * self.span ** 2) / (6 * self.thickness)

		# Find the flexural stress at each deflection
		force_s1 = 0
		force_s2 = 0

		s_1_not_found = True
		s_2_not_found = True

		for datapoint in self.dataset:
			if datapoint[2] >= s_1 and s_1_not_found:
				s_1_not_found = False
				force_s1 = float(datapoint[1])

			if datapoint[2] >= s_2 and s_2_not_found:
				s_2_not_found = False
				force_s2 = float(datapoint[1])

			if not s_1_not_found and not s_2_not_found:
				break
		
		stress_s1 = (3 * force_s1 * self.span) / (2 * self.width * self.thickness ** 2)
		stress_s2 = (3 * force_s2 * self.span) / (2 * self.width * self.thickness ** 2)

		self.flexural_modulus = (stress_s2 - stress_s1) / (e_f2 - e_f1) / 1000
		self.flexural_strength = (3 * self.peak_load * self.span) / (2 * self.width * self.thickness ** 2)

		print("For test ID {:} the flexural modulus is {:.2f} GPa and flexural strength is {:.1f} MPa".format(self.test_ID, self.flexural_modulus, self.flexural_strength))