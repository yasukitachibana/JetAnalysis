# JetAnalysis by Yasuki Tachibana

The code to analyze Jet Observerbles for MC calculations

## Installation
cern ROOT, Pythia8, FastJet and FastJet Contrib are requreid. 

### ROOT
```
conda config --set channel_priority strict
conda create -c conda-forge --name [YOUR_CONDA_ENVIRONMENT_FOR_ROOT] root
```

### FastJet

1. Download
    ```
    mkdir -p [PATH_OF_DIRECTORY_FOR_FASTJET]
    cd [PATH_OF_DIRECTORY_FOR_FASTJET]
    wget http://fastjet.fr/repo/fastjet-3.4.0.tar.gz
    tar zxvf fastjet-3.4.0.tar.gz
    cd fastjet-3.4.0
    ```
    Do not put `[PATH_OF_DIRECTORY_FOR_FASTJET]` in Google Drive. 
    You will get stuck with the installation. 


1. Configure 

    On Mac
    ```
    ./configure --prefix=$PWD/../fastjet-install
    ```


    On Wayne State Grid
    ```
    ./configure --prefix=$PWD/../fastjet-install CXXFLAGS="-fPIC -pipe -Wall -std=c++17 -Wno-reorder -Wno-unused-variable  -Wno-sign-compare -Wno-unused-but-set-variable -Wno-parentheses -fext-numeric-literals"
    ```
    
1. Preparation before Compiling

    To remedy the issue of `no template named 'auto_ptr' in namespace 'std'` (on Mac), comment out as below, in the file of `[PATH_OF_DIRECTORY_FOR_FASTJET]/fastjet-3.4.0/include/fastjet/config_auto.h`:

    ```
    /* compile the deprecated parts of the interface using auto-ptr */
    #ifndef FASTJET_HAVE_AUTO_PTR_INTERFACE 
    // #define FASTJET_HAVE_AUTO_PTR_INTERFACE  /*Comment Out This Line!*/ 
    #endif
    ```

1. Make
    ```
    make
    make check
    make install
    ```

1. Edit .zshrc or .bashrc
    ```
    export FASTJETINSTALLDIR=[PATH_OF_DIRECTORY_FOR_FASTJET]
    export FASTJET=${FASTJETINSTALLDIR}/fastjet-install
    ```

### FastJet Contrib
1. Download
    ```
    cd [PATH_OF_DIRECTORY_FOR_FASTJET]
    wget http://fastjet.hepforge.org/contrib/downloads/fjcontrib-1.048.tar.gz
    tar zxvf fjcontrib-1.048.tar.gz
    cd fjcontrib-1.048
    ```

1. Configure

    On Mac
    ```
    ./configure --fastjet-config=$PWD/../fastjet-3.4.0/fastjet-config
    ```

    On Wayne State Grid
    ```
    ./configure --fastjet-config=$PWD/../fastjet-3.4.0/fastjet-config --prefix=$PWD/../fastjet-install CXXFLAGS="-fPIC -pipe -Wall -std=c++17 -Wno-reorder -Wno-unused-variable  -Wno-sign-compare -Wno-unused-but-set-variable -Wno-parentheses -fext-numeric-literals"
    ```

1. Make
    ```
    make
    make check
    make install
    ```


### Pythia8

Pythia8 is used only for the particle table (charge, mass, etc.). Use the latest version (8.303 or later is required).
Older versions, e.g. 8.240, do not have f_0(500) (PID: 9000221), and the analysis stops when it is in the input data.

## Build the code

If you use ROOT of anaconda, you first need to activate the conda environment for ROOT.
```
conda activate [YOUR_CONDA_ENVIRONMENT_FOR_ROOT]
```

Then build the code using CMake.
```
cd [PATH_OF_JETANALYSIS]
mkdir build
cd build
cmake ..
make -j
```

CMake looks for Pythia8 in `$PYTHIA8_DIR`. To specify it by hand
```
cmake -DPYTHIA8_DIR=[PATH_OF_PYTHIA8] ..
```
If the `build` directory was already configured with another version, remove `CMakeCache.txt` first.

## Run the code

1. Test Run
    ```
    mkdir -p [DIRECTORY_FOR_TEST_OUTPUT]
    ./Main ../config/test.xml ../test_data [DIRECTORY_FOR_TEST_OUTPUT]
    ```
    Please check whether there is any error or not. 

1. Run
    ```
    ./Main [PATH_FOR_XML_FILE] [DIRECTORY_OF_INPUT_DATA] [DIRECTORY_OUTPUT]
    ```
